"""Usage tracking and quota awareness for every provider.

Counts requests and tokens per provider per day, knows when each provider's daily quota
resets, notices when a provider has discontinued the model you configured, and answers
one question for the router: "can I use this provider right now?"

Nothing here calls a provider, so reading usage never spends quota.
"""

import asyncio
import json
import logging
import os
import re
import time
from collections import deque
from dataclasses import dataclass, field
from datetime import datetime, time as dtime, timedelta
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from app import config

log = logging.getLogger("archon.usage")

# Statuses. "hard" ones are never tried; everything else is tried when it is the best option left.
READY, NEAR_LIMIT, EXHAUSTED, COOLING, RATE_LIMITED, NO_KEY, BLOCKED, DISCONTINUED = (
    "ready", "near_limit", "exhausted", "cooling_down", "rate_limited", "no_key", "blocked", "discontinued",
)
HARD = {EXHAUSTED, NO_KEY, BLOCKED, DISCONTINUED}

# Words providers use when a model has been removed, renamed or made paid.
_GONE_HINTS = (
    "does not exist", "no longer available", "unavailable for free", "deprecated", "decommission",
    "retired", "no provider serves", "no endpoints found", "not a valid model", "model not found",
)


@dataclass
class Availability:
    status: str
    reason: str = ""
    available_at: float | None = None  # epoch seconds, when it should work again

    @property
    def usable(self) -> bool:
        return self.status == READY


@dataclass
class StreamReport:
    """Filled in by a provider while it streams, so the router can record real token counts."""
    tokens_in: int | None = None
    tokens_out: int | None = None


def estimate_tokens(text: str) -> int:
    """Rough token count (about 4 characters per token) for providers that don't report it."""
    return max(1, len(text) // 4)


def parse_duration(value: str | None) -> float | None:
    """Parse reset hints like '7.66s', '2m59.56s' or '1h2m' into seconds."""
    if not value:
        return None
    parts = re.findall(r"(\d+(?:\.\d+)?)(ms|h|m|s)", value.strip())
    if not parts:
        return None
    unit = {"ms": 0.001, "s": 1, "m": 60, "h": 3600}
    return sum(float(n) * unit[u] for n, u in parts)


def classify_error(exc: Exception) -> tuple[str, float, str]:
    """Work out what kind of failure this is. Returns (kind, cooldown_seconds, reason).

    kinds: gone (model discontinued), auth (key rejected), daily (daily quota used up,
    wait for the reset), rate (short limit), timeout, error.
    """
    code = getattr(exc, "status_code", None) or getattr(exc, "code", None)
    text = str(exc).lower()

    if code in (404, 410) or (code == 400 and any(h in text for h in _GONE_HINTS)):
        return "gone", config.COOLDOWN_AUTH_SECONDS, "model discontinued or not available to your key"
    if code in (401, 403):
        return "auth", config.COOLDOWN_AUTH_SECONDS, "API key rejected"
    if code == 429:
        norm = re.sub(r"[\s_\-']", "", text)
        if "perday" in norm or "daily" in norm:
            return "daily", 0.0, "daily quota used up"
        m = re.search(r"(?:retry in|try again in|retrydelay\W+)\s*([0-9hms.]+)", text)
        wait = parse_duration(m.group(1)) if m else None
        if wait:
            return "rate", min(max(wait + 1, 5.0), 3600.0), "rate limited by provider"
        return "rate", config.COOLDOWN_RATE_LIMIT_SECONDS, "rate limited by provider"
    if isinstance(exc, asyncio.TimeoutError):
        return "timeout", config.COOLDOWN_ERROR_SECONDS, "too slow to respond"
    return "error", config.COOLDOWN_ERROR_SECONDS, "recent error"


@dataclass
class ProviderState:
    name: str
    role: str
    model: str
    limits: dict
    configured: bool = True
    blocked_reason: str = ""
    day: str = ""
    requests: int = 0
    tokens_in: int = 0
    tokens_out: int = 0
    errors: int = 0
    last_error: str | None = None
    last_used: float | None = None
    cooldown_until: float = 0.0
    cooldown_reason: str = ""
    gone_model: str = ""  # the model that was found discontinued ("" = none)
    gone_reason: str = ""
    gone_at: float | None = None
    catalog: dict | None = None  # result of the last "Check models": {listed, note, checked_at}
    reported: dict | None = None  # numbers the provider itself sent back in headers
    recent: deque = field(default_factory=deque)  # request times in the last minute
    tok_recent: deque = field(default_factory=deque)  # (time, tokens) pairs from the last minute

    @property
    def discontinued(self) -> bool:
        return bool(self.gone_model) and self.gone_model == self.model

    @property
    def tz(self) -> ZoneInfo:
        try:
            return ZoneInfo(self.limits["tz"])
        except ZoneInfoNotFoundError:
            log.warning("unknown timezone %r for %s, using UTC", self.limits["tz"], self.name)
            return ZoneInfo("UTC")

    def today(self, now: float) -> str:
        return datetime.fromtimestamp(now, self.tz).date().isoformat()

    def next_reset(self, now: float) -> float:
        local = datetime.fromtimestamp(now, self.tz)
        tomorrow = local.date() + timedelta(days=1)
        return datetime.combine(tomorrow, dtime(0, 0), tzinfo=self.tz).timestamp()

    def roll_day(self, now: float) -> None:
        """Start a fresh day of counters when the provider's quota day has changed."""
        today = self.today(now)
        if today != self.day:
            self.day = today
            self.requests = self.tokens_in = self.tokens_out = self.errors = 0
            self.reported = None

    @property
    def tokens(self) -> int:
        return self.tokens_in + self.tokens_out

    def trim_minute(self, now: float) -> None:
        while self.recent and self.recent[0] < now - 60:
            self.recent.popleft()
        while self.tok_recent and self.tok_recent[0][0] < now - 60:
            self.tok_recent.popleft()

    def tokens_last_minute(self, now: float) -> int:
        self.trim_minute(now)
        return sum(n for _, n in self.tok_recent)

    def token_wait(self, now: float, needed: int) -> float | None:
        """Seconds until `needed` more tokens fit under the per-minute limit (0 = fits now).

        None means it can never fit, because the request alone is bigger than the limit.
        """
        limit = self.limits["tpm"]
        if not limit:
            return 0.0
        need = max(needed, 1)  # even with no size estimate, a spent budget counts as "not now"
        if need > limit:
            return None
        used = self.tokens_last_minute(now)
        if used + need <= limit:
            return 0.0
        for t, n in self.tok_recent:  # oldest first: wait until enough of them age out
            used -= n
            if used + need <= limit:
                return max(0.0, t + 60 - now)
        return 60.0


class UsageTracker:
    def __init__(self, path: str):
        self.path = path
        self.state: dict[str, ProviderState] = {}

    # ---- setup ----------------------------------------------------------
    def register(self, name: str, role: str, model: str, configured: bool, blocked_reason: str = "") -> None:
        st = ProviderState(name, role, model, config.limits_for(name), configured, blocked_reason)
        st.roll_day(time.time())
        self.state[name] = st

    def load(self) -> None:
        """Restore today's counters saved by a previous run."""
        try:
            with open(self.path, encoding="utf-8") as f:
                saved = json.load(f)
        except (FileNotFoundError, ValueError, OSError):
            return
        now = time.time()
        for name, st in self.state.items():
            s = saved.get(name)
            if not isinstance(s, dict):
                continue
            # "Discontinued" belongs to one specific model: if you changed the model in .env, forget it.
            if s.get("gone_model") and s.get("gone_model") == st.model:
                st.gone_model = s["gone_model"]
                st.gone_reason = s.get("gone_reason", "")
                st.gone_at = s.get("gone_at")
            if s.get("day") != st.today(now):
                continue  # a different day: counters start from zero
            st.day = s["day"]
            for key in ("requests", "tokens_in", "tokens_out", "errors"):
                setattr(st, key, int(s.get(key, 0)))
            st.last_used = s.get("last_used")
            st.last_error = s.get("last_error")
            st.cooldown_until = float(s.get("cooldown_until", 0.0))
            st.cooldown_reason = s.get("cooldown_reason", "")

    def _save(self) -> None:
        data = {
            n: {
                "day": s.day, "requests": s.requests, "tokens_in": s.tokens_in, "tokens_out": s.tokens_out,
                "errors": s.errors, "last_used": s.last_used, "last_error": s.last_error,
                "cooldown_until": s.cooldown_until, "cooldown_reason": s.cooldown_reason,
                "gone_model": s.gone_model, "gone_reason": s.gone_reason, "gone_at": s.gone_at,
            }
            for n, s in self.state.items()
        }
        try:
            os.makedirs(os.path.dirname(self.path), exist_ok=True)
            tmp = self.path + ".tmp"
            with open(tmp, "w", encoding="utf-8") as f:
                json.dump(data, f)
            os.replace(tmp, self.path)  # atomic: a crash never leaves a half-written file
        except OSError:
            log.warning("could not save usage to %s", self.path, exc_info=True)

    # ---- recording ------------------------------------------------------
    def record_request(self, name: str) -> None:
        """Count one successful request (called when the first token arrives)."""
        st, now = self.state[name], time.time()
        st.roll_day(now)
        st.requests += 1
        st.last_used = now
        st.recent.append(now)
        self._save()

    def record_tokens(self, name: str, tokens_in: int, tokens_out: int) -> None:
        st, now = self.state[name], time.time()
        st.roll_day(now)
        st.tokens_in += max(0, tokens_in)
        st.tokens_out += max(0, tokens_out)
        if tokens_in + tokens_out > 0:
            st.tok_recent.append((now, max(0, tokens_in) + max(0, tokens_out)))
        self._save()

    def record_error(self, name: str, exc: Exception, cooldown: float | None = None, reason: str = "") -> str:
        """Record a failed attempt and return its kind (see classify_error).

        Pass cooldown/reason only to force a plain short cooldown; otherwise the error is classified.
        A cooldown is started once and never pushed later by repeated failures.
        """
        st, now = self.state[name], time.time()
        st.roll_day(now)
        st.errors += 1
        st.last_error = self._scrub(f"{type(exc).__name__}: {exc}")[:200]

        if cooldown is None:
            kind, cooldown, reason = classify_error(exc)
        else:
            kind = "error"

        if kind == "gone":
            st.gone_model, st.gone_reason, st.gone_at = st.model, reason, now
            log.warning("%s: model %s looks discontinued (%s)", name, st.model, st.last_error)
        elif st.cooldown_until <= now:
            st.cooldown_until = st.next_reset(now) if kind == "daily" else now + cooldown
            st.cooldown_reason = reason
        self._save()
        return kind

    def record_catalog(self, name: str, listed: bool | None, note: str) -> None:
        """Store the result of asking a provider whether the configured model is still listed.

        listed: True (still offered), False (gone), None (could not tell).
        """
        st, now = self.state[name], time.time()
        st.catalog = {"listed": listed, "note": note, "checked_at": now}
        if listed is False:
            st.gone_model, st.gone_reason, st.gone_at = st.model, note, now
        elif listed is True and name != "nvidia" and st.discontinued:
            # A one-off 404 can be temporary. For NVIDIA the list can still show retired models, so it never clears.
            st.gone_model = st.gone_reason = ""
            st.gone_at = None
        self._save()

    def record_headers(self, name: str, headers) -> None:
        """Keep the quota numbers a provider reports (e.g. Groq's x-ratelimit-* headers)."""
        def num(key):
            try:
                return int(float(headers.get(key)))
            except (TypeError, ValueError):
                return None

        rem_req = num("x-ratelimit-remaining-requests")
        rem_tok = num("x-ratelimit-remaining-tokens")
        if rem_req is None and rem_tok is None:
            return
        st, now = self.state[name], time.time()
        st.reported = {"remaining_requests": rem_req, "remaining_tokens": rem_tok, "at": now}
        # If the provider says it is out, believe it and wait for the reset time it gave.
        if rem_req == 0 or rem_tok == 0:
            wait = parse_duration(headers.get("x-ratelimit-reset-requests" if rem_req == 0 else "x-ratelimit-reset-tokens"))
            if wait:
                st.cooldown_until = max(st.cooldown_until, now + min(wait, 86400))
                st.cooldown_reason = "provider reports its limit is used up"

    @staticmethod
    def _scrub(text: str) -> str:
        """Never let an API key leak into the usage endpoint through an error message."""
        keys = [config.GEMINI_API_KEY] + [s["api_key"] for s in config.OPENAI_COMPAT.values()]
        for key in filter(None, keys):
            text = text.replace(key, "***")
        return text

    # ---- decisions ------------------------------------------------------
    def availability(self, name: str, needed_tokens: int = 0) -> Availability:
        """Can this provider take a request now? needed_tokens is the rough size of the prompt about to be sent."""
        st, now = self.state[name], time.time()
        st.roll_day(now)
        lim = st.limits

        if not st.configured:
            return Availability(NO_KEY, "no API key in .env")
        if st.blocked_reason:
            return Availability(BLOCKED, st.blocked_reason)
        if st.discontinued:
            return Availability(
                DISCONTINUED,
                f"{st.gone_reason}. Change {name.upper()}_MODEL in .env and restart.",
            )

        reset = st.next_reset(now)
        if lim["rpd"] and st.requests >= lim["rpd"]:
            return Availability(EXHAUSTED, "daily request limit reached", reset)
        if lim["tpd"] and st.tokens >= lim["tpd"]:
            return Availability(EXHAUSTED, "daily token limit reached", reset)

        if st.cooldown_until > now:
            return Availability(COOLING, st.cooldown_reason or "recent error", st.cooldown_until)

        st.trim_minute(now)
        if lim["rpm"] and len(st.recent) >= lim["rpm"]:
            return Availability(RATE_LIMITED, "per-minute request limit reached", st.recent[0] + 60)
        if lim["tpm"]:
            wait = st.token_wait(now, needed_tokens)
            if wait is None:
                return Availability(RATE_LIMITED, "this request is larger than the per-minute token limit")
            if wait > 0:
                return Availability(RATE_LIMITED, "per-minute token limit reached", now + wait)

        frac = config.SWITCH_AT_FRACTION
        if lim["rpd"] and st.requests >= lim["rpd"] * frac:
            return Availability(NEAR_LIMIT, f"over {int(frac * 100)}% of daily requests", reset)
        if lim["tpd"] and st.tokens >= lim["tpd"] * frac:
            return Availability(NEAR_LIMIT, f"over {int(frac * 100)}% of daily tokens", reset)
        return Availability(READY)

    # ---- reporting ------------------------------------------------------
    def snapshot(self) -> dict:
        now = time.time()
        providers = []
        for name, st in self.state.items():
            av = self.availability(name)
            lim = st.limits
            providers.append({
                "id": name,
                "name": config.DISPLAY_NAMES.get(name, name),
                "role": st.role,
                "model": st.model,
                "status": av.status,
                "status_reason": av.reason,
                "available_at": av.available_at,
                "discontinued": st.discontinued,
                "discontinued_at": st.gone_at if st.discontinued else None,
                "catalog": st.catalog,
                "requests_used": st.requests,
                "requests_limit": lim["rpd"] or None,
                "requests_remaining": max(0, lim["rpd"] - st.requests) if lim["rpd"] else None,
                "tokens_used": st.tokens,
                "tokens_in": st.tokens_in,
                "tokens_out": st.tokens_out,
                "tokens_limit": lim["tpd"] or None,
                "tokens_remaining": max(0, lim["tpd"] - st.tokens) if lim["tpd"] else None,
                "requests_per_minute_limit": lim["rpm"] or None,
                "requests_last_minute": len(st.recent),
                "tokens_per_minute_limit": lim["tpm"] or None,
                "tokens_last_minute": st.tokens_last_minute(now),
                "tokens_minute_remaining": max(0, lim["tpm"] - st.tokens_last_minute(now)) if lim["tpm"] else None,
                # True when no token limit of any kind is configured, so the card can say so
                # instead of looking unlimited.
                "token_limit_unset": not (lim["tpd"] or lim["tpm"]),
                "reported": st.reported,
                "resets_at": st.next_reset(now),
                "reset_tz": lim["tz"],
                "last_used": st.last_used,
                "errors_today": st.errors,
                "last_error": st.last_error,
            })
        configured = [p for p in providers if p["status"] != NO_KEY]
        return {
            "generated_at": now,
            "roles": config.ROLE_PROVIDERS,
            "switch_at_fraction": config.SWITCH_AT_FRACTION,
            "next_reset_at": min((p["resets_at"] for p in configured), default=None),
            "providers": providers,
        }


tracker = UsageTracker(config.USAGE_FILE)