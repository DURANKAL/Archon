"""Role-based router.

Picks providers by role (primary / secondary / fallback1 / fallback2), skips any that are
out of free quota, discontinued, or paused after a failure, and records usage so the
dashboard stays accurate.
"""

import asyncio
import logging
import time
from collections.abc import AsyncIterator, Callable
from dataclasses import dataclass
from functools import partial

from app import config, gemini, openai_compat
from app.errors import LLMError
from app.schemas import ChatMessage
from app.usage import (
    DISCONTINUED, EXHAUSTED, NEAR_LIMIT, NO_KEY, READY,
    StreamReport, estimate_tokens, tracker,
)

log = logging.getLogger("archon.llm")


@dataclass
class Provider:
    name: str
    role: str
    model: str
    stream: Callable[[list[ChatMessage], StreamReport], AsyncIterator[str]]


@dataclass
class GenerationResult:
    """Filled in by llm_stream so the caller can store which provider answered and what it cost.

    provider/model are set when the first token arrives; token counts are set when the stream
    ends for any reason (finished, failed, or stopped by the caller).
    """
    provider: str | None = None
    model: str | None = None
    role: str | None = None
    tokens_in: int | None = None
    tokens_out: int | None = None


def _build_providers() -> dict[str, Provider]:
    """One entry per role. Providers that have no key or would cost money are registered but never used."""
    providers: dict[str, Provider] = {}
    for role in config.ROLES:
        name = config.ROLE_PROVIDERS[role]
        if name in providers:
            log.warning("'%s' is assigned to more than one role; using it for '%s' only", name, providers[name].role)
            continue
        if name == "gemini":
            model, key, fn = config.GEMINI_MODEL, config.GEMINI_API_KEY, gemini.stream
        elif name in config.OPENAI_COMPAT:
            spec = config.OPENAI_COMPAT[name]
            model, key, fn = spec["model"], spec["api_key"], partial(openai_compat.stream, name)
        else:
            log.warning("Unknown provider '%s' for role '%s', ignoring it", name, role)
            continue

        blocked = config.paid_model_reason(name, model) if key else ""
        if blocked:
            log.warning("%s disabled to protect you from charges: %s", name, blocked)
        tracker.register(name, role, model, configured=bool(key), blocked_reason=blocked or "")
        providers[name] = Provider(name, role, model, fn)
    tracker.load()
    log.info("roles: %s", ", ".join(f"{p.role}={p.name}/{p.model}" for p in providers.values()))
    return providers


PROVIDERS = _build_providers()


# ---- What kind of task is this? ------------------------------------------
_HINTS = (
    "explain", "analy", "compare", "debug", "refactor", "step by step", "step-by-step", "implement",
    "design", "architecture", "trade-off", "tradeoff", "derive", "prove", "optimi", "algorithm",
    "write a", "function", "regex", "sql", "essay", "summariz", "summarise", "pros and cons",
)


def classify(messages: list[ChatMessage]) -> str:
    """Cheap rule-of-thumb: 'complex' for long input, code, or analytical wording. No model call, no quota."""
    last = messages[-1].content
    text = last.lower()
    score = 0
    score += 2 if len(last) > 600 else 1 if len(last) > 250 else 0
    score += 2 if "```" in last else 0
    score += min(2, sum(1 for h in _HINTS if h in text))
    score += 1 if len(messages) > 12 else 0
    return "complex" if score >= 2 else "simple"


def role_order(kind: str) -> list[str]:
    first = ("secondary", "primary") if kind == "complex" else ("primary", "secondary")
    return [*first, "fallback1", "fallback2"]


def _prepare(messages: list[ChatMessage]) -> list[ChatMessage]:
    recent = messages[-config.MAX_HISTORY_MESSAGES :]
    while recent and recent[0].role != "user":
        recent = recent[1:]  # conversation must start with a user message
    return recent


async def _close(agen: AsyncIterator[str]) -> None:
    try:
        await agen.aclose()  # type: ignore[attr-defined]
    except Exception:
        pass


def pick_candidates(kind: str, needed_tokens: int = 0) -> tuple[list[Provider], list]:
    """Return providers to try, best first, plus every provider with its availability.

    Order: ready providers in role order, then providers held in reserve (over 90% of
    their daily quota). Providers that are cooling down, rate limited, out of quota,
    discontinued, keyless or paid-model are NEVER called: probing a paused provider only
    earns another error.
    """
    ready, reserve, avails = [], [], []
    for role in role_order(kind):
        p = next((p for p in PROVIDERS.values() if p.role == role), None)
        if p is None:
            continue
        av = tracker.availability(p.name, needed_tokens)
        avails.append((p, av))
        if av.status == READY:
            ready.append(p)
        elif av.status == NEAR_LIMIT:
            reserve.append(p)
    return ready + reserve, avails


def _busy_message(avails) -> str:
    """Explain why nothing could answer. Availability is re-read now, so the numbers are current."""
    now = time.time()
    fresh = [tracker.availability(p.name) for p, _ in avails]
    live = [av for av in fresh if av.status != NO_KEY]

    if live and all(av.status == DISCONTINUED for av in live):
        return (
            "Every configured AI model has been discontinued. Open the Providers panel, "
            "then update the model names in backend/.env and restart the backend."
        )

    # Discontinued providers never come back on their own, so they don't count towards the wait.
    waiting = [av for av in live if av.status != DISCONTINUED]
    times = [av.available_at for av in waiting if av.available_at]
    if not times:
        return "All AI providers are busy right now. Please try again in a minute."

    wait = max(0, int(min(times) - now))
    if wait < 90:
        return f"All AI providers are busy right now. Please try again in {max(wait, 5)} seconds."

    mins = wait // 60
    when = f"{mins} minutes" if mins < 120 else f"about {mins // 60} hours"
    if all(av.status == EXHAUSTED for av in waiting):
        return f"Every free AI quota is used up for now. The first one frees up in {when}."
    return f"No AI provider is available right now (errors or limits). Try again in about {when}."


async def llm_stream(
    messages: list[ChatMessage], mode: str = "auto", result: GenerationResult | None = None
) -> AsyncIterator[str]:
    if not any(tracker.state[n].configured for n in PROVIDERS):
        raise LLMError("No AI provider is configured. Add at least one API key to backend/.env.")

    prepared = _prepare(messages)
    if not prepared:
        raise LLMError("There is no user message to answer.")

    kind = mode if mode in ("simple", "complex") else classify(prepared)
    # Rough size of what we are about to send, so a provider whose per-minute token budget is
    # nearly spent is skipped before it returns an error.
    needed = sum(estimate_tokens(m.content) for m in prepared) + estimate_tokens(config.SYSTEM_PROMPT)
    candidates, avails = pick_candidates(kind, needed)
    log.info("task=%s order=%s", kind, [p.name for p in candidates] or "none")

    for provider in candidates:
        report = StreamReport()
        agen = provider.stream(prepared, report)
        started = time.monotonic()

        # Wait for the first token only briefly; a busy provider gets skipped, not waited on.
        try:
            first = await asyncio.wait_for(agen.__anext__(), config.FIRST_TOKEN_TIMEOUT_SECONDS)
        except StopAsyncIteration:
            log.warning("%s returned an empty reply, trying next", provider.name)
            tracker.record_error(provider.name, LLMError("empty reply"), config.COOLDOWN_ERROR_SECONDS, "empty reply")
            continue
        except Exception as exc:  # includes timeouts, 429s, 5xx, auth errors
            await _close(agen)
            failure = tracker.record_error(provider.name, exc)
            log.warning(
                "%s failed after %.1fs [%s] (%s: %s), trying next",
                provider.name, time.monotonic() - started, failure, type(exc).__name__, str(exc)[:200],
            )
            continue

        tracker.record_request(provider.name)
        if result is not None:
            result.provider, result.model, result.role = provider.name, provider.model, provider.role
        log.info("answering with %s/%s as %s (first token in %.1fs)", provider.name, provider.model, provider.role, time.monotonic() - started)
        out_chars = len(first)
        try:
            yield first
            # Streaming started: we can't switch providers mid-reply, but we can stop a stalled one.
            while True:
                try:
                    token = await asyncio.wait_for(agen.__anext__(), config.STREAM_IDLE_TIMEOUT_SECONDS)
                except StopAsyncIteration:
                    return
                out_chars += len(token)
                yield token
        except Exception as exc:
            tracker.record_error(provider.name, exc)
            log.exception("%s failed mid-reply", provider.name)
            raise LLMError("The reply was cut off. Please try again.") from exc
        finally:
            await _close(agen)
            # Real counts if the provider sent them, otherwise a rough estimate (about 4 characters per token).
            tin = report.tokens_in if report.tokens_in is not None else sum(estimate_tokens(m.content) for m in prepared)
            tout = report.tokens_out if report.tokens_out is not None else max(1, out_chars // 4)
            tracker.record_tokens(provider.name, tin, tout)
            if result is not None:
                result.tokens_in, result.tokens_out = tin, tout

    raise LLMError(_busy_message(avails))