"""Logging for Archon.

Every log line is one JSON object (LOG_FORMAT=json, the default) or a readable line (LOG_FORMAT=text,
handy in development). Every line written while a request is being handled carries that request's id,
so one failure can be followed through the router, the database and the generation task with a single
search. The same id is sent back to the caller in the X-Request-ID response header.

Never logged: message text, query strings (search terms are user text), cookies, pairing codes and
API keys. Configured API keys are also scrubbed from any line that would contain one.
"""

import asyncio
import contextvars
import json
import logging
import logging.handlers
import os
import re
import sys
import time
import uuid
from datetime import datetime, timezone

from app import config

# The id of the request being handled. Tasks and threads started from a request (the reply generation
# task, asyncio.to_thread) copy it, so their lines carry the id of the request that started them.
request_id_var: contextvars.ContextVar[str | None] = contextvars.ContextVar("archon_request_id", default=None)

# Attributes every LogRecord has. Anything else on a record came from `extra=` and is logged as a field.
_STANDARD_ATTRS = frozenset(logging.LogRecord("x", 0, "x", 0, "x", (), None).__dict__) | {
    "message", "asctime", "request_id",
}


def _iso(ts: float) -> str:
    return datetime.fromtimestamp(ts, timezone.utc).strftime("%Y-%m-%dT%H:%M:%S.%f")[:-3] + "Z"


def _fields(record: logging.LogRecord) -> dict:
    return {k: v for k, v in record.__dict__.items() if k not in _STANDARD_ATTRS and not k.startswith("_")}


def _scrub(text: str, secrets: tuple[str, ...]) -> str:
    for secret in secrets:
        text = text.replace(secret, "[redacted]")
    return text


class RequestIdFilter(logging.Filter):
    """Stamps every record with the current request id (or None outside a request)."""

    def filter(self, record: logging.LogRecord) -> bool:
        record.request_id = request_id_var.get()
        return True


class JsonFormatter(logging.Formatter):
    """One JSON object per line. Core fields always win over `extra=` fields of the same name."""

    def __init__(self, secrets: tuple[str, ...] = ()):
        super().__init__()
        self._secrets = tuple(s for s in secrets if len(s) >= 8)

    def format(self, record: logging.LogRecord) -> str:
        entry = {"ts": _iso(record.created), "level": record.levelname, "logger": record.name, "msg": record.getMessage()}
        rid = getattr(record, "request_id", None) or request_id_var.get()
        if rid:
            entry["request_id"] = rid
        for key, value in _fields(record).items():
            entry.setdefault(key, value)
        if record.exc_info:
            entry["exc"] = self.formatException(record.exc_info)
        return _scrub(json.dumps(entry, ensure_ascii=False, default=str), self._secrets)


class TextFormatter(logging.Formatter):
    """Readable single lines for development. Newlines in messages are escaped so a line stays a line."""

    def __init__(self, secrets: tuple[str, ...] = ()):
        super().__init__()
        self._secrets = tuple(s for s in secrets if len(s) >= 8)

    def format(self, record: logging.LogRecord) -> str:
        rid = getattr(record, "request_id", None) or request_id_var.get() or "-"
        when = datetime.fromtimestamp(record.created).strftime("%H:%M:%S")
        msg = record.getMessage().replace("\r", "\\r").replace("\n", "\\n")
        fields = " ".join(f"{k}={json.dumps(v, ensure_ascii=False, default=str)}" for k, v in _fields(record).items())
        line = f"{when} {record.levelname:<7} {record.name} [{rid}] {msg}" + (f"  {fields}" if fields else "")
        if record.exc_info:
            line += "\n" + self.formatException(record.exc_info)
        return _scrub(line, self._secrets)


def _configured_secrets() -> tuple[str, ...]:
    keys = [config.GEMINI_API_KEY, *(spec["api_key"] for spec in config.OPENAI_COMPAT.values())]
    return tuple(k for k in keys if len(k) >= 8)


def setup_logging(
    level: str | None = None, fmt: str | None = None, log_file: str | None = None,
    secrets: tuple[str, ...] | None = None,
) -> None:
    """Configure the root logger. Safe to call more than once: it replaces its own handlers."""
    level_name = (level or config.LOG_LEVEL).upper()
    numeric = logging.getLevelName(level_name)
    bad_level = None
    if not isinstance(numeric, int):
        numeric, bad_level = logging.INFO, level_name

    secrets = _configured_secrets() if secrets is None else secrets
    json_formatter = JsonFormatter(secrets)
    console_formatter = TextFormatter(secrets) if (fmt or config.LOG_FORMAT).lower() == "text" else json_formatter

    root = logging.getLogger()
    for handler in list(root.handlers):
        if getattr(handler, "_archon", False):
            root.removeHandler(handler)
            handler.close()

    handlers: list[logging.Handler] = []
    console = logging.StreamHandler(sys.stderr)
    console.setFormatter(console_formatter)
    handlers.append(console)

    # The file is always JSON. Tests do not write to the real log folder.
    path = config.LOG_FILE if log_file is None else log_file
    file_error = None
    if path and path.lower() not in ("none", "off") and not (log_file is None and "pytest" in sys.modules):
        try:
            os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
            file_handler = logging.handlers.RotatingFileHandler(
                path, maxBytes=config.LOG_MAX_MB * 1024 * 1024, backupCount=config.LOG_BACKUPS,
                encoding="utf-8", delay=True,
            )
            file_handler.setFormatter(json_formatter)
            handlers.append(file_handler)
        except OSError as exc:
            file_error = f"{path}: {exc.strerror or type(exc).__name__}"

    for handler in handlers:
        handler.addFilter(RequestIdFilter())
        handler._archon = True  # type: ignore[attr-defined]
        root.addHandler(handler)
    root.setLevel(numeric)

    # uvicorn: its error log goes through our handlers; its access log is replaced by ours (one line per request).
    for name in ("uvicorn", "uvicorn.error"):
        lg = logging.getLogger(name)
        lg.handlers.clear()
        lg.propagate = True
    access = logging.getLogger("uvicorn.access")
    access.handlers.clear()
    access.propagate = False
    access.disabled = True
    # httpx logs full request URLs at INFO. Keep that out of the logs.
    for name in ("httpx", "httpcore"):
        logging.getLogger(name).setLevel(logging.WARNING)

    notes = logging.getLogger("archon.logging")
    if bad_level:
        notes.warning("LOG_LEVEL %r is not a level name; using INFO", bad_level)
    if file_error:
        notes.warning("could not open the log file (%s); logging to the console only", file_error)


# ---- one access line per request ---------------------------------------------------------
_ID_OK = re.compile(r"^[A-Za-z0-9._-]{8,64}$")
QUIET_PATHS = frozenset({"/api/health", "/api/ready"})  # polled by service monitors: successes are DEBUG
access_log = logging.getLogger("archon.access")


class RequestContextMiddleware:
    """Pure ASGI middleware (not BaseHTTPMiddleware, which can interfere with streaming replies).

    Gives each request an id (a caller-supplied X-Request-ID is accepted only if it is short and made of
    safe characters), puts it in request_id_var, returns it in the X-Request-ID header, and writes one
    access line when the response has finished. For a streaming reply that is when the stream ends.
    """

    def __init__(self, app):
        self.app = app

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return

        incoming = next((v.decode("latin-1") for k, v in scope.get("headers", ()) if k == b"x-request-id"), None)
        rid = incoming if incoming and _ID_OK.match(incoming) else uuid.uuid4().hex[:16]
        token = request_id_var.set(rid)
        started = time.perf_counter()
        status, responded, failure = 500, False, None

        async def send_with_id(message):
            nonlocal status, responded
            if message["type"] == "http.response.start":
                status, responded = message["status"], True
                message = {**message, "headers": [*message.get("headers", ()), (b"x-request-id", rid.encode("ascii"))]}
            await send(message)

        try:
            await self.app(scope, receive, send_with_id)
        except asyncio.CancelledError:
            if not responded:
                status = 499  # the client went away before a response started
            raise
        except Exception as exc:
            failure = exc
            raise
        finally:
            ms = round((time.perf_counter() - started) * 1000)
            path = scope.get("path", "")
            if failure is not None and not responded:
                level = logging.ERROR
            elif path in QUIET_PATHS and status < 400:
                level = logging.DEBUG
            elif status >= 500:
                level = logging.ERROR
            elif status in (403, 429):
                level = logging.WARNING
            else:
                level = logging.INFO
            fields = {"method": scope.get("method"), "path": path[:200], "status": status, "ms": ms}
            device = (scope.get("state") or {}).get("device")
            if isinstance(device, dict) and device.get("id"):
                fields["device_id"] = device["id"]
            access_log.log(
                level, "request", extra=fields,
                exc_info=(type(failure), failure, failure.__traceback__) if failure is not None else None,
            )
            request_id_var.reset(token)
