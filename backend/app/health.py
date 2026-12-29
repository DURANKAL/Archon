"""Model catalog check.

Asks each provider whether the model you configured is still offered (and, for OpenRouter,
still free). This lists models; it does not run a chat request, so it does not use up
chat quota. It cannot prove a provider has spare free quota today, only that the model
has not been discontinued.
"""

import asyncio
import logging
import time

import httpx

from app import config, gemini
from app.errors import LLMError
from app.usage import tracker

log = logging.getLogger("archon.health")

_MIN_GAP_SECONDS = 5.0  # ignore button-mashing
_last_run = 0.0
_lock = asyncio.Lock()


async def _check_openai_compat(name: str) -> tuple[bool | None, str]:
    spec = config.OPENAI_COMPAT[name]
    url = spec["base_url"].rstrip("/") + "/models"
    try:
        async with httpx.AsyncClient(timeout=10) as client:
            r = await client.get(url, headers={"Authorization": f"Bearer {spec['api_key']}"})
    except httpx.HTTPError as exc:
        return None, f"could not reach the provider ({type(exc).__name__})"

    if r.status_code in (401, 403):
        return None, "API key rejected"
    if r.status_code != 200:
        return None, f"model list returned HTTP {r.status_code}"
    try:
        items = [m for m in r.json().get("data", []) if isinstance(m, dict)]
    except ValueError:
        return None, "model list was not valid JSON"

    entry = next((m for m in items if m.get("id") == spec["model"]), None)
    if entry is None:
        return False, "model is no longer in the provider's model list"

    if name == "openrouter":
        pricing = entry.get("pricing") or {}
        try:
            paid = any(float(pricing.get(k) or 0) > 0 for k in ("prompt", "completion"))
        except (TypeError, ValueError):
            paid = False
        if paid:
            return False, "model is no longer free on OpenRouter"
    if name == "nvidia":
        return True, "listed (NVIDIA's list can still show retired models)"
    return True, "still listed"


async def _check_gemini() -> tuple[bool | None, str]:
    try:
        await gemini.get_client().aio.models.get(model=config.GEMINI_MODEL)
        return True, "still listed"
    except LLMError as exc:
        return None, str(exc)
    except Exception as exc:
        code = getattr(exc, "code", None)
        if code == 404:
            return False, "model is no longer in the provider's model list"
        if code in (401, 403):
            return None, "API key rejected"
        return None, f"could not check ({type(exc).__name__})"


async def check_all() -> None:
    """Check every configured, non-blocked provider and record the results."""
    global _last_run
    async with _lock:
        if time.monotonic() - _last_run < _MIN_GAP_SECONDS:
            return
        _last_run = time.monotonic()

        names = [n for n, st in tracker.state.items() if st.configured and not st.blocked_reason]

        async def one(name: str):
            try:
                if name == "gemini":
                    return name, await _check_gemini()
                if name in config.OPENAI_COMPAT:
                    return name, await _check_openai_compat(name)
            except Exception as exc:  # never let one provider break the whole check
                log.warning("model check for %s failed: %s", name, type(exc).__name__)
                return name, (None, f"could not check ({type(exc).__name__})")
            return name, (None, "no check available")

        for name, (listed, note) in await asyncio.gather(*(one(n) for n in names)):
            tracker.record_catalog(name, listed, note)
            log.info("model check %s/%s: %s (%s)", name, tracker.state[name].model, listed, note)
