"""Device pairing and sessions.

There are no accounts. A device pairs once with a short-lived, single-use code created on the server
(`python -m app.cli pair`, or from an already paired device) and then holds a random 32-byte token in an
HttpOnly cookie. Only the SHA-256 hash of the token (and of the pairing code) is stored, so a copy of the
database cannot be used to sign in. Sessions slide: each use pushes the expiry SESSION_DAYS ahead.
A revoked or expired device gets a 401 and must pair again.
"""

import hashlib
import logging
import math
import re
import secrets
import threading
import time
from collections import deque
from datetime import datetime, timedelta, timezone
from urllib.parse import urlparse

from fastapi import HTTPException, Request
from sqlalchemy import delete, select

from app import config
from app.database.engine import session_scope
from app.database.events import add_event
from app.database.models import Device, PairingCode, now_iso
from app.store import NotFound

log = logging.getLogger("archon.auth")  # never log pairing codes or tokens

# 32 symbols, no 0/O/1/I: easy to read aloud and type on a phone. 8 symbols = 40 bits.
CODE_ALPHABET = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789"
CODE_LENGTH = 8
LAST_SEEN_INTERVAL_SECONDS = 60


class PairingError(Exception):
    """The pairing code is wrong, expired or already used. Deliberately says nothing more."""


class RateLimited(Exception):
    def __init__(self, retry_after: int):
        super().__init__("Too many failed pairing attempts.")
        self.retry_after = retry_after


def _iso(dt: datetime) -> str:
    return dt.strftime("%Y-%m-%dT%H:%M:%S.%f")[:-3] + "Z"


def _now() -> datetime:
    return datetime.now(timezone.utc)


def hash_secret(value: str) -> str:
    return hashlib.sha256(value.encode("utf-8")).hexdigest()


def normalize_code(code: str) -> str:
    return re.sub(r"[^A-Za-z0-9]", "", code).upper()


def format_code(code: str) -> str:
    return f"{code[:4]}-{code[4:]}"


def device_view(d: Device, current_id: str | None = None) -> dict:
    """Never includes the token hash."""
    view = {
        "id": d.id, "name": d.name, "user_agent": d.user_agent, "created_at": d.created_at,
        "last_seen_at": d.last_seen_at, "expires_at": d.expires_at, "revoked_at": d.revoked_at,
    }
    if current_id is not None:
        view["current"] = d.id == current_id
    return view


# ---- failed-attempt limiter ------------------------------------------------------------
class FailureLimiter:
    """At most PAIRING_MAX_FAILURES_PER_MINUTE failed attempts in any 60 seconds, counted in total."""

    WINDOW = 60.0

    def __init__(self) -> None:
        self._times: deque[float] = deque()
        self._lock = threading.Lock()

    def _trim(self, now: float) -> None:
        while self._times and now - self._times[0] >= self.WINDOW:
            self._times.popleft()

    def retry_after(self) -> int:
        """Seconds to wait, or 0 if an attempt is allowed now."""
        with self._lock:
            now = time.monotonic()
            self._trim(now)
            if len(self._times) >= config.PAIRING_MAX_FAILURES_PER_MINUTE:
                return max(1, math.ceil(self.WINDOW - (now - self._times[0])))
            return 0

    def record_failure(self) -> None:
        with self._lock:
            self._times.append(time.monotonic())

    def reset(self) -> None:
        with self._lock:
            self._times.clear()


pairing_limiter = FailureLimiter()


# ---- pairing -------------------------------------------------------------------------
def create_pairing_code(minutes: int | None = None) -> dict:
    code = "".join(secrets.choice(CODE_ALPHABET) for _ in range(CODE_LENGTH))
    expires_at = _iso(_now() + timedelta(minutes=minutes or config.PAIRING_CODE_MINUTES))
    with session_scope() as s:
        s.execute(delete(PairingCode).where(PairingCode.expires_at < now_iso()))  # tidy old codes
        s.add(PairingCode(code_hash=hash_secret(code), expires_at=expires_at))
    log.info("pairing code created", extra={"expires_at": expires_at})
    return {"code": format_code(code), "expires_at": expires_at}


def pair_device(code: str, name: str, user_agent: str | None) -> tuple[dict, str]:
    """Use a pairing code to register a device. Returns (device, token); the token is shown only once."""
    wait = pairing_limiter.retry_after()
    if wait:
        log.warning("pairing blocked: too many failed attempts", extra={"retry_after": wait})
        raise RateLimited(wait)

    normalized = normalize_code(code)
    token = secrets.token_urlsafe(32)  # 32 random bytes
    device: dict | None = None
    if len(normalized) == CODE_LENGTH:
        with session_scope() as s:
            now = now_iso()
            pc = s.scalar(select(PairingCode).where(PairingCode.code_hash == hash_secret(normalized)))
            if pc is not None and pc.used_at is None and pc.expires_at > now:
                d = Device(
                    name=name.strip() or "Unnamed device",
                    token_hash=hash_secret(token),
                    user_agent=(user_agent or "")[:300] or None,
                    expires_at=_iso(_now() + timedelta(days=config.SESSION_DAYS)),
                )
                s.add(d)
                s.flush()
                pc.used_at, pc.device_id = now, d.id
                device = device_view(d)
    if device is None:
        pairing_limiter.record_failure()
        log.warning("pairing failed: code invalid, expired or already used")
        raise PairingError()
    log.info("device paired", extra={"device_id": device["id"], "device_name": device["name"]})
    return device, token


# ---- sessions ------------------------------------------------------------------------
def authenticate(token: str | None) -> dict | None:
    """Return the device for a session token, or None if it is unknown, revoked or expired."""
    if not token:
        return None
    with session_scope() as s:
        d = s.scalar(select(Device).where(Device.token_hash == hash_secret(token)))
        now = now_iso()
        if d is None or d.revoked_at is not None or d.expires_at <= now:
            reason = "unknown token" if d is None else "revoked" if d.revoked_at is not None else "expired"
            log.info("session rejected: %s", reason, extra={"device_id": d.id if d else None})
            return None
        # Sliding expiry, written at most once a minute so reads stay cheap.
        if d.last_seen_at is None or d.last_seen_at <= _iso(_now() - timedelta(seconds=LAST_SEEN_INTERVAL_SECONDS)):
            d.last_seen_at = now
            d.expires_at = _iso(_now() + timedelta(days=config.SESSION_DAYS))
        return device_view(d)


def list_devices(current_id: str | None = None) -> list[dict]:
    """Devices that are not revoked, oldest first."""
    with session_scope() as s:
        rows = s.scalars(select(Device).where(Device.revoked_at.is_(None)).order_by(Device.created_at))
        return [device_view(d, current_id) for d in rows]


def revoke_device(device_id: str) -> dict:
    """The device's next request gets a 401. Safe to repeat."""
    newly_revoked = False
    with session_scope() as s:
        d = s.get(Device, device_id)
        if d is None:
            raise NotFound("Device not found.")
        if d.revoked_at is None:
            d.revoked_at = now_iso()
            add_event(s, "device.revoked", d.id)
            newly_revoked = True
        view = device_view(d)
    if newly_revoked:  # logged after the transaction committed
        log.info("device revoked", extra={"device_id": view["id"], "device_name": view["name"]})
    return view


# ---- request checks (FastAPI dependencies) ------------------------------------------------
def require_device(request: Request) -> dict | None:
    """Reject requests that do not carry a valid device session. Does nothing when AUTH_REQUIRED is false."""
    if not config.AUTH_REQUIRED:
        return None
    device = authenticate(request.cookies.get(config.COOKIE_NAME))
    if device is None:
        raise HTTPException(status_code=401, detail="Not signed in. Pair this device again.")
    request.state.device = device
    return device


_SAFE_METHODS = {"GET", "HEAD", "OPTIONS"}


def check_origin(request: Request) -> None:
    """Defence in depth next to SameSite=Strict: a state-changing request from a browser must come from
    this server's own origin (or a configured one). Requests with no Origin header (curl, scripts) pass:
    they still need the session cookie."""
    if request.method in _SAFE_METHODS:
        return
    origin = request.headers.get("origin")
    if not origin:
        return
    allowed_hosts = {h for h in (request.headers.get("host"), request.headers.get("x-forwarded-host")) if h}
    if origin in config.FRONTEND_ORIGINS or origin in config.EXTRA_ALLOWED_ORIGINS:
        return
    if urlparse(origin).netloc in allowed_hosts:
        return
    raise HTTPException(status_code=403, detail="This request came from an origin that is not allowed.")
