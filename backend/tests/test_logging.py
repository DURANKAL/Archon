"""Milestone 5: request ids, structured logs, strict .env parsing and startup checks.

The middleware is exercised with a tiny ASGI app, so these tests need no database and no real provider.
"""

import asyncio
import json
import logging
import os
from unittest import mock

from app import config
from app.logging_config import (
    JsonFormatter, RequestContextMiddleware, RequestIdFilter, TextFormatter, request_id_var,
)


class _Capture(logging.Handler):
    """Collects formatted lines (and levels) from the loggers we are watching."""

    def __init__(self, formatter):
        super().__init__(logging.DEBUG)
        self.setFormatter(formatter)
        self.addFilter(RequestIdFilter())
        self.lines: list[str] = []
        self.levels: list[int] = []

    def emit(self, record):
        self.lines.append(self.format(record))
        self.levels.append(record.levelno)


def _run(app, path="/api/x", method="GET", headers=(), query=b""):
    """Call the middleware around `app`; return (response messages, captured access/test log lines)."""
    capture = _Capture(JsonFormatter())
    loggers = [logging.getLogger("archon.access"), logging.getLogger("archon.test")]
    for lg in loggers:
        lg.addHandler(capture)
        lg.setLevel(logging.DEBUG)
    sent: list[dict] = []
    error = None

    async def receive():
        return {"type": "http.request", "body": b"", "more_body": False}

    async def send(message):
        sent.append(message)

    scope = {"type": "http", "method": method, "path": path, "query_string": query, "headers": list(headers)}
    try:
        try:
            asyncio.run(RequestContextMiddleware(app)(scope, receive, send))
        except Exception as exc:  # the middleware must re-raise failures
            error = exc
    finally:
        for lg in loggers:
            lg.removeHandler(capture)
    return sent, [json.loads(line) for line in capture.lines], capture.levels, error


def _ok_app(status=200, device=None):
    async def app(scope, receive, send):
        logging.getLogger("archon.test").info("inside the request")
        if device:
            scope.setdefault("state", {})["device"] = device
        await send({"type": "http.response.start", "status": status, "headers": [(b"content-type", b"text/plain")]})
        await send({"type": "http.response.body", "body": b"ok"})
    return app


def _header(sent, name):
    start = next(m for m in sent if m["type"] == "http.response.start")
    return next((v.decode() for k, v in start["headers"] if k == name), None)


# ---- request ids -------------------------------------------------------------------
def test_response_gets_a_generated_request_id():
    sent, _, _, _ = _run(_ok_app())
    rid = _header(sent, b"x-request-id")
    assert rid and len(rid) == 16


def test_safe_incoming_id_is_kept_and_unsafe_one_replaced():
    sent, _, _, _ = _run(_ok_app(), headers=[(b"x-request-id", b"client-abc-12345")])
    assert _header(sent, b"x-request-id") == "client-abc-12345"
    for bad in (b"short", b"has space in it !!", b"x" * 200, b"line\nbreak-injection"):
        sent, _, _, _ = _run(_ok_app(), headers=[(b"x-request-id", bad)])
        assert _header(sent, b"x-request-id") != bad.decode("latin-1")
        assert len(_header(sent, b"x-request-id")) == 16


def test_lines_inside_the_request_carry_its_id_and_it_is_cleared_afterwards():
    sent, lines, _, _ = _run(_ok_app())
    rid = _header(sent, b"x-request-id")
    assert [l["request_id"] for l in lines] == [rid, rid]  # the line from inside, then the access line
    assert request_id_var.get() is None


# ---- access line ---------------------------------------------------------------------
def test_access_line_has_fields_and_never_the_query_string():
    _, lines, _, _ = _run(_ok_app(), path="/api/search", query=b"q=my+private+words")
    access = next(l for l in lines if l["logger"] == "archon.access")
    assert (access["method"], access["path"], access["status"]) == ("GET", "/api/search", 200)
    assert isinstance(access["ms"], int)
    assert "private" not in json.dumps(lines)


def test_device_id_is_logged_when_the_app_authenticated_one():
    _, lines, _, _ = _run(_ok_app(device={"id": "dev-1", "name": "Pixel"}))
    access = next(l for l in lines if l["logger"] == "archon.access")
    assert access["device_id"] == "dev-1" and "Pixel" not in json.dumps(access)


def test_levels_follow_the_status():
    assert _run(_ok_app(401))[2][-1] == logging.INFO
    assert _run(_ok_app(403))[2][-1] == logging.WARNING
    assert _run(_ok_app(429))[2][-1] == logging.WARNING
    assert _run(_ok_app(503))[2][-1] == logging.ERROR
    assert _run(_ok_app(200), path="/api/health")[2][-1] == logging.DEBUG  # monitors poll this
    assert _run(_ok_app(503), path="/api/ready")[2][-1] == logging.ERROR  # but a failing check is not quiet


def test_a_crash_is_logged_with_the_traceback_and_re_raised():
    async def boom(scope, receive, send):
        raise RuntimeError("kaboom")

    _, lines, levels, error = _run(boom)
    assert isinstance(error, RuntimeError)
    access = lines[-1]
    assert access["status"] == 500 and "kaboom" in access["exc"] and levels[-1] == logging.ERROR


def test_non_http_scopes_pass_through():
    seen = []

    async def app(scope, receive, send):
        seen.append(scope["type"])

    asyncio.run(RequestContextMiddleware(app)({"type": "lifespan"}, None, None))
    assert seen == ["lifespan"]


# ---- formatters ------------------------------------------------------------------------
def _record(msg="hello", exc=False, **extra):
    record = logging.LogRecord("archon.t", logging.INFO, __file__, 1, msg, (), None)
    record.__dict__.update(extra)
    if exc:
        try:
            raise ValueError("bad value")
        except ValueError:
            import sys
            record.exc_info = sys.exc_info()
    return record


def test_json_line_is_one_object_with_extras_and_core_fields_win():
    line = JsonFormatter().format(_record("hello", device_id="d1", level="HACKED"))
    assert "\n" not in line
    data = json.loads(line)
    assert data["msg"] == "hello" and data["device_id"] == "d1" and data["level"] == "INFO"


def test_json_includes_exception_text():
    data = json.loads(JsonFormatter().format(_record("failed", exc=True)))
    assert "ValueError: bad value" in data["exc"]


def test_configured_keys_are_scrubbed_from_both_formats():
    secret = "sk-test-1234567890abcdef"
    record = _record(f"provider said: bad key {secret}", note=f"key={secret}")
    assert secret not in JsonFormatter((secret,)).format(record)
    assert secret not in TextFormatter((secret,)).format(record)
    assert "[redacted]" in JsonFormatter((secret,)).format(record)


def test_text_format_keeps_a_line_a_line():
    line = TextFormatter().format(_record("one\ntwo", name_field="a\nb"))
    assert "\n" not in line


# ---- strict .env reading -------------------------------------------------------------------
def test_blank_values_use_the_default():
    with mock.patch.dict(os.environ, {"T_INT": "  ", "T_FLOAT": "", "T_BOOL": " ", "T_STR": ""}):
        assert config._int_env("T_INT", 7) == 7
        assert config._float_env("T_FLOAT", 1.5) == 1.5
        assert config._bool_env("T_BOOL", True) is True
        assert config._str_env("T_STR", "x") == "x"


def test_bad_values_stop_startup_with_the_setting_name():
    for fn, value in ((config._int_env, "12x"), (config._float_env, "fast"), (config._bool_env, "tru")):
        with mock.patch.dict(os.environ, {"T_BAD": value}):
            try:
                fn("T_BAD", 1 if fn is config._int_env else 1.0 if fn is config._float_env else True)
            except RuntimeError as exc:
                assert "T_BAD" in str(exc)
            else:
                raise AssertionError(f"{fn.__name__} accepted {value!r}")


def test_booleans_accept_the_usual_spellings():
    for text, expected in (("TRUE", True), ("yes", True), ("1", True), ("Off", False), ("no", False), ("0", False)):
        with mock.patch.dict(os.environ, {"T_B": text}):
            assert config._bool_env("T_B", not expected) is expected


# ---- startup checks ------------------------------------------------------------------------
def test_validate_reports_each_bad_setting_by_name():
    with mock.patch.object(config, "SESSION_DAYS", 0), mock.patch.object(config, "LOG_FORMAT", "xml"), \
         mock.patch.object(config, "FIRST_TOKEN_TIMEOUT_SECONDS", 0):
        errors, _ = config.validate()
    text = " ".join(errors)
    assert "SESSION_DAYS" in text and "LOG_FORMAT" in text and "FIRST_TOKEN_TIMEOUT_SECONDS" in text


def test_validate_warns_about_secure_cookies_on_plain_http():
    with mock.patch.object(config, "COOKIE_SECURE", True), \
         mock.patch.object(config, "FRONTEND_ORIGINS", ["http://192.168.1.20:5173"]):
        _, warnings = config.validate()
    assert any("COOKIE_SECURE" in w for w in warnings)
    with mock.patch.object(config, "COOKIE_SECURE", True), \
         mock.patch.object(config, "FRONTEND_ORIGINS", ["http://localhost:5173"]):
        _, warnings = config.validate()
    assert not any("COOKIE_SECURE" in w for w in warnings)


def test_startup_summary_contains_no_secrets():
    with mock.patch.object(config, "GEMINI_API_KEY", "AIza-secret-value-123456"):
        summary = json.dumps(config.public_summary())
    assert "secret-value" not in summary and "gemini" in summary


# ---- setup ---------------------------------------------------------------------------------
def test_setup_writes_json_to_the_file_and_can_be_repeated():
    import tempfile
    from app.logging_config import setup_logging

    root = logging.getLogger()
    old_level = root.level

    def archon_handlers():
        return [h for h in root.handlers if getattr(h, "_archon", False)]

    try:
        with tempfile.TemporaryDirectory() as folder:
            path = os.path.join(folder, "logs", "archon.log")  # the folder does not exist yet
            setup_logging(level="INFO", fmt="text", log_file=path, secrets=())
            setup_logging(level="INFO", fmt="text", log_file=path, secrets=())  # no duplicate handlers
            assert len(archon_handlers()) == 2  # one console, one file
            logging.getLogger("archon.t").info("hello file", extra={"device_id": "d1"})
            for handler in archon_handlers():
                handler.flush()
            with open(path, encoding="utf-8") as fh:
                data = json.loads(fh.readline())  # the file is JSON even when the console is text
            assert data["msg"] == "hello file" and data["device_id"] == "d1"
            setup_logging(level="INFO", fmt="json", log_file="none", secrets=())  # releases the file
            assert len(archon_handlers()) == 1
    finally:
        for handler in archon_handlers():
            root.removeHandler(handler)
            handler.close()
        root.setLevel(old_level)


def test_an_unknown_log_level_falls_back_to_info():
    from app.logging_config import setup_logging

    root = logging.getLogger()
    old_level = root.level
    try:
        setup_logging(level="LOUD", fmt="json", log_file="none", secrets=())
        assert root.level == logging.INFO
    finally:
        for handler in [h for h in root.handlers if getattr(h, "_archon", False)]:
            root.removeHandler(handler)
            handler.close()
        root.setLevel(old_level)
