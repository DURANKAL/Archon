import os

from dotenv import load_dotenv

load_dotenv()


# ---- Reading .env safely ---------------------------------------------------
# A blank value means "use the default". A value that cannot be read stops the server at startup with
# a message that names the setting, instead of silently becoming something else.
def _str_env(key: str, default: str) -> str:
    return os.getenv(key, "").strip() or default


def _int_env(key: str, default: int) -> int:
    raw = os.getenv(key, "").strip()
    if not raw:
        return default
    try:
        return int(raw)
    except ValueError:
        raise RuntimeError(
            f"{key} in backend/.env must be a whole number, but it is {raw!r}. "
            "If two settings ended up on one line, put each on its own line."
        ) from None


def _float_env(key: str, default: float) -> float:
    raw = os.getenv(key, "").strip()
    if not raw:
        return default
    try:
        return float(raw)
    except ValueError:
        raise RuntimeError(f"{key} in backend/.env must be a number, but it is {raw!r}.") from None


_TRUE, _FALSE = {"1", "true", "yes", "on"}, {"0", "false", "no", "off"}


def _bool_env(key: str, default: bool) -> bool:
    """Strict on purpose: a typo in a security flag (AUTH_REQUIRED=tru) must not quietly switch it off."""
    raw = os.getenv(key, "").strip().lower()
    if not raw:
        return default
    if raw in _TRUE:
        return True
    if raw in _FALSE:
        return False
    raise RuntimeError(f"{key} in backend/.env must be true or false, but it is {raw!r}.")


FRONTEND_ORIGINS = [
    origin.strip()
    for origin in os.getenv("FRONTEND_ORIGINS", "http://localhost:5173").split(",")
    if origin.strip()
]

# ---- Roles ---------------------------------------------------------------
# Each role is filled by one provider. Change a line in .env to swap who does what.
#   primary    - everyday conversation and simple questions
#   secondary  - heavier tasks (long input, code, analysis, step-by-step reasoning)
#   fallback1/2 - used only when the roles above are unavailable or out of free quota
ROLES = ("primary", "secondary", "fallback1", "fallback2")
ROLE_PROVIDERS = {
    "primary": os.getenv("ROLE_PRIMARY", "gemini").strip().lower(),
    "secondary": os.getenv("ROLE_SECONDARY", "groq").strip().lower(),
    "fallback1": os.getenv("ROLE_FALLBACK1", "nvidia").strip().lower(),
    "fallback2": os.getenv("ROLE_FALLBACK2", "openrouter").strip().lower(),
}

# If a provider sends no first token within this time, move to the next one.
# Reasoning models (gpt-oss, Nemotron) think before they answer, so give them room.
FIRST_TOKEN_TIMEOUT_SECONDS = _float_env("FIRST_TOKEN_TIMEOUT_SECONDS", 25.0)
# If a stream goes silent for this long mid-reply, give up on it.
STREAM_IDLE_TIMEOUT_SECONDS = _float_env("STREAM_IDLE_TIMEOUT_SECONDS", 30.0)
# Hard cap on a single HTTP request (safety net; the two timeouts above do the real work).
REQUEST_TIMEOUT_SECONDS = _float_env("REQUEST_TIMEOUT_SECONDS", 45.0)

# After a failure, skip that provider for a while so users don't wait on it again.
COOLDOWN_RATE_LIMIT_SECONDS = _float_env("COOLDOWN_RATE_LIMIT_SECONDS", 60.0)
COOLDOWN_ERROR_SECONDS = _float_env("COOLDOWN_ERROR_SECONDS", 30.0)
COOLDOWN_AUTH_SECONDS = _float_env("COOLDOWN_AUTH_SECONDS", 600.0)

# Only send the most recent messages: saves free-tier tokens and speeds up replies.
# Groq's free tier allows only ~8K tokens per minute per model, so keep this modest.
MAX_HISTORY_MESSAGES = _int_env("MAX_HISTORY_MESSAGES", 10)

# ---- Quota awareness -----------------------------------------------------
# Once a provider has used this fraction of its daily limit, it is held in reserve:
# other providers are tried first and it is used only if nothing else is available.
SWITCH_AT_FRACTION = _float_env("SWITCH_AT_FRACTION", 0.9)
# Where usage counters are saved so a restart doesn't forget today's usage.
USAGE_FILE = os.getenv("USAGE_FILE", os.path.join(os.path.dirname(os.path.dirname(__file__)), "data", "usage.json"))

# Free-tier limits change often and differ per model/account. Check your own console and
# set the real values in .env. A limit of 0 means "unknown / don't enforce" (usage is still counted).
#   <NAME>_DAILY_REQUEST_LIMIT, <NAME>_REQUESTS_PER_MINUTE,
#   <NAME>_DAILY_TOKEN_LIMIT,   <NAME>_TOKENS_PER_MINUTE,  <NAME>_RESET_TZ
# Gemini's free tier limits requests per minute, requests per day and tokens per MINUTE: it has no
# daily token limit, so leave GEMINI_DAILY_TOKEN_LIMIT at 0 and set GEMINI_TOKENS_PER_MINUTE instead.
_LIMIT_DEFAULTS = {
    #            req/day, req/min, tokens/day, tokens/min, timezone the daily quota resets in
    "gemini":     (200,   10,      0,        0,           "America/Los_Angeles"),  # placeholders: read AI Studio
    "groq":       (1000,  30,      200000,   8000,        "UTC"),                  # gpt-oss-120b free plan (Groq docs)
    "nvidia":     (0,     20,      0,        0,           "UTC"),                  # no published daily cap
    "openrouter": (50,    20,      0,        0,           "UTC"),                  # :free models, under 10 credits bought
}
DISPLAY_NAMES = {"gemini": "Gemini Flash", "groq": "Groq", "nvidia": "NVIDIA", "openrouter": "OpenRouter"}


def limits_for(name: str) -> dict:
    rpd, rpm, tpd, tpm, tz = _LIMIT_DEFAULTS.get(name, (0, 0, 0, 0, "UTC"))
    p = name.upper()
    return {
        "rpd": _int_env(f"{p}_DAILY_REQUEST_LIMIT", rpd),
        "rpm": _int_env(f"{p}_REQUESTS_PER_MINUTE", rpm),
        "tpd": _int_env(f"{p}_DAILY_TOKEN_LIMIT", tpd),
        "tpm": _int_env(f"{p}_TOKENS_PER_MINUTE", tpm),
        "tz": os.getenv(f"{p}_RESET_TZ", "").strip() or tz,
    }


# ---- Gemini (uses Google's own SDK) --------------------------------------
GEMINI_API_KEY = os.getenv("GEMINI_API_KEY", "").strip()
GEMINI_MODEL = os.getenv("GEMINI_MODEL", "gemini-3.6-flash").strip()
GEMINI_THINKING_LEVEL = os.getenv("GEMINI_THINKING_LEVEL", "low").strip()


# ---- OpenAI-compatible providers -----------------------------------------
# Each reads <NAME>_API_KEY and <NAME>_MODEL from .env. Free-tier model names
# change often (several were retired in 2026), so check each provider's model
# list if you get a 404 or 410.
def _compat(name: str, base_url: str, default_model: str) -> dict:
    prefix = name.upper()
    return {
        "base_url": os.getenv(f"{prefix}_BASE_URL", base_url).strip(),
        "api_key": os.getenv(f"{prefix}_API_KEY", "").strip(),
        "model": os.getenv(f"{prefix}_MODEL", default_model).strip(),
    }


OPENAI_COMPAT = {
    "groq": _compat("groq", "https://api.groq.com/openai/v1", "openai/gpt-oss-120b"),
    "cerebras": _compat("cerebras", "https://api.cerebras.ai/v1", "gpt-oss-120b"),
    "nvidia": _compat("nvidia", "https://integrate.api.nvidia.com/v1", "nvidia/nemotron-3-super-120b-a12b"),
    "openrouter": _compat("openrouter", "https://openrouter.ai/api/v1", "nvidia/nemotron-3.5-lightning:free"),
}

SYSTEM_PROMPT = """You are Archon, a calm, precise assistant.

- Answer clearly and concisely; use Markdown (lists, code blocks) when it helps.
- Be honest. If you don't know something, say so instead of guessing.
- Stay on the user's topic and keep a confident, friendly tone.
- Later, you will answer from the user's own uploaded documents; when that
  happens, rely on those documents and say when they don't contain the answer.
"""

# ---- Cost protection -----------------------------------------------------
def paid_model_reason(name: str, model: str) -> str | None:
    """Return a reason if this provider/model could bill money, else None.

    Archon only ever uses free tiers. OpenRouter is the one provider where a single
    model name tells us (free models end in ':free'), so that is enforced in code.
    For Gemini, Groq and NVIDIA, free vs paid is a property of your account: keep
    billing disabled on those projects and going over the limit gives an error, not a bill.
    """
    if name == "openrouter" and not model.endswith(":free"):
        return f"'{model}' is not a free OpenRouter model (name must end in ':free')"
    return None

# ---- Database (Phase 4.5) ------------------------------------------------
BACKEND_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DATA_DIR = os.getenv("DATA_DIR", os.path.join(BACKEND_DIR, "data"))
DATABASE_PATH = os.getenv("DATABASE_PATH", os.path.join(DATA_DIR, "archon.db"))
SQLITE_BUSY_TIMEOUT_MS = _int_env("SQLITE_BUSY_TIMEOUT_MS", 5000)

# How often (seconds) the text of a streaming reply is saved to the database.
STREAM_SAVE_INTERVAL_SECONDS = _float_env("STREAM_SAVE_INTERVAL_SECONDS", 0.5)

# Device sessions (used from milestone 3): days a device stays signed in, pushed ahead on every use.
SESSION_DAYS = _int_env("SESSION_DAYS", 30)
# Secure cookies need HTTPS: leave on for Tailscale, set to false for plain-HTTP development.
COOKIE_SECURE = _bool_env("COOKIE_SECURE", True)

# The built React app (npm run build in frontend/). When this folder has an index.html, the server also serves
# the app, so a phone opens one address and the client needs no CORS. Leave it unbuilt in development.
FRONTEND_DIST = os.getenv("FRONTEND_DIST", os.path.join(os.path.dirname(BACKEND_DIR), "frontend", "dist"))

# Change-log (events table) retention in days. 0 = keep forever.
EVENT_RETENTION_DAYS = _int_env("EVENT_RETENTION_DAYS", 0)


# ---- Authentication (milestones 3 and 4) -----------------------------------
# When true (the default), every endpoint except /api/health, /api/ready and /api/auth/pair needs a paired
# device. Set AUTH_REQUIRED=false in your development .env until the React app can pair (Phase 4.6).
AUTH_REQUIRED = _bool_env("AUTH_REQUIRED", True)
COOKIE_NAME = _str_env("COOKIE_NAME", "archon_session")
# The browser keeps the cookie this long; the server-side sliding expiry (SESSION_DAYS) is what really decides.
COOKIE_MAX_AGE_DAYS = 400
PAIRING_CODE_MINUTES = _int_env("PAIRING_CODE_MINUTES", 10)
# Failed pairing attempts allowed per minute in total (not per client: behind Tailscale everything looks local).
PAIRING_MAX_FAILURES_PER_MINUTE = _int_env("PAIRING_MAX_FAILURES_PER_MINUTE", 5)
# Extra origins allowed to make state-changing requests, besides the server's own host and FRONTEND_ORIGINS.
EXTRA_ALLOWED_ORIGINS = [o.strip() for o in os.getenv("EXTRA_ALLOWED_ORIGINS", "").split(",") if o.strip()]


# ---- Logging (milestone 5) -------------------------------------------------
# LOG_FORMAT: "json" (one object per line, the default) or "text" (readable, for development).
# LOG_FILE: where the rotating JSON log goes; set LOG_FILE=none to log to the console only.
# A Windows service has no console, so the file is what you read there.
LOG_LEVEL = _str_env("LOG_LEVEL", "INFO").upper()
LOG_FORMAT = _str_env("LOG_FORMAT", "json").lower()
LOG_FILE = _str_env("LOG_FILE", os.path.join(DATA_DIR, "logs", "archon.log"))
LOG_MAX_MB = _int_env("LOG_MAX_MB", 5)
LOG_BACKUPS = _int_env("LOG_BACKUPS", 5)


# ---- Startup checks (milestone 5) ------------------------------------------
def _provider_names_with_keys() -> list[str]:
    names = ["gemini"] if GEMINI_API_KEY else []
    names += [n for n, spec in OPENAI_COMPAT.items() if spec["api_key"]]
    return sorted(names)


def validate() -> tuple[list[str], list[str]]:
    """Return (errors, warnings). main.py refuses to start when there are errors."""
    errors: list[str] = []
    warnings: list[str] = []
    for key, value, minimum in (
        ("SESSION_DAYS", SESSION_DAYS, 1),
        ("PAIRING_CODE_MINUTES", PAIRING_CODE_MINUTES, 1),
        ("PAIRING_MAX_FAILURES_PER_MINUTE", PAIRING_MAX_FAILURES_PER_MINUTE, 1),
        ("MAX_HISTORY_MESSAGES", MAX_HISTORY_MESSAGES, 1),
        ("LOG_MAX_MB", LOG_MAX_MB, 1),
        ("LOG_BACKUPS", LOG_BACKUPS, 0),
    ):
        if value < minimum:
            errors.append(f"{key} must be at least {minimum} (it is {value}).")
    for key, value in (
        ("FIRST_TOKEN_TIMEOUT_SECONDS", FIRST_TOKEN_TIMEOUT_SECONDS),
        ("STREAM_IDLE_TIMEOUT_SECONDS", STREAM_IDLE_TIMEOUT_SECONDS),
        ("REQUEST_TIMEOUT_SECONDS", REQUEST_TIMEOUT_SECONDS),
        ("STREAM_SAVE_INTERVAL_SECONDS", STREAM_SAVE_INTERVAL_SECONDS),
    ):
        if value <= 0:
            errors.append(f"{key} must be greater than 0 (it is {value}).")
    if LOG_FORMAT not in ("json", "text"):
        errors.append(f"LOG_FORMAT must be json or text (it is {LOG_FORMAT!r}).")
    if LOG_LEVEL not in ("DEBUG", "INFO", "WARNING", "ERROR", "CRITICAL"):
        errors.append(f"LOG_LEVEL must be DEBUG, INFO, WARNING, ERROR or CRITICAL (it is {LOG_LEVEL!r}).")
    if not 0 < SWITCH_AT_FRACTION <= 1:
        errors.append(f"SWITCH_AT_FRACTION must be above 0 and at most 1 (it is {SWITCH_AT_FRACTION}).")

    if not _provider_names_with_keys():
        warnings.append("No AI provider API key is set, so chat will fail. Add a key to backend/.env.")
    if COOKIE_SECURE:
        for origin in FRONTEND_ORIGINS + EXTRA_ALLOWED_ORIGINS:
            host = origin.split("://", 1)[-1].split("/", 1)[0].rsplit(":", 1)[0]
            if origin.startswith("http://") and host not in ("localhost", "127.0.0.1", "[::1]"):
                warnings.append(
                    f"COOKIE_SECURE is on but {origin} is plain http: browsers will not keep the session "
                    "cookie there. Use https (Tailscale serve) or set COOKIE_SECURE=false for development."
                )
    return errors, warnings


def public_summary() -> dict:
    """Settings that are safe to log at startup. No keys, tokens or other secrets."""
    file_logging = LOG_FILE.lower() not in ("none", "off")
    return {
        "auth_required": AUTH_REQUIRED, "cookie_secure": COOKIE_SECURE, "session_days": SESSION_DAYS,
        "database": DATABASE_PATH, "log_level": LOG_LEVEL, "log_format": LOG_FORMAT,
        "log_file": LOG_FILE if file_logging else None, "roles": dict(ROLE_PROVIDERS),
        "providers_with_keys": _provider_names_with_keys(),
    }
