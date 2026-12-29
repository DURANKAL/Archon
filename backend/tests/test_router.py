import asyncio

import pytest

from tests import fake_provider

pytestmark = pytest.mark.asyncio(loop_scope="function")


async def ask(llm, text, mode="auto", history=None):
    from app.schemas import ChatMessage
    msgs = (history or []) + [ChatMessage(role="user", content=text)]
    return "".join([t async for t in llm.llm_stream(msgs, mode)])


ALL_KEYS = dict(GEMINI_API_KEY="g", GROQ_API_KEY="good-groq", NVIDIA_API_KEY="good-nv", OPENROUTER_API_KEY="good-or")


def K(**over):
    return {**ALL_KEYS, **over}


def snap():
    from app.usage import tracker
    return {p["id"]: p for p in tracker.snapshot()["providers"]}


async def test_classifier(archon):
    llm = archon(**ALL_KEYS)
    from app.schemas import ChatMessage as M
    assert llm.classify([M(role="user", content="hi, how are you?")]) == "simple"
    assert llm.classify([M(role="user", content="Explain step by step how to debug this function")]) == "complex"
    assert llm.classify([M(role="user", content="```py\nprint(1)\n```\nwhy?")]) == "complex"
    assert llm.classify([M(role="user", content="x" * 700)]) == "complex"


async def test_simple_goes_to_primary_complex_to_secondary(archon):
    llm = archon(**ALL_KEYS)
    assert "gemini" in await ask(llm, "hello there")
    assert "good-groq" in await ask(llm, "Explain step by step how to implement an algorithm")
    assert "good-groq" in await ask(llm, "hello", mode="complex")   # explicit override
    assert "gemini" in await ask(llm, "Explain step by step", mode="simple")


async def test_usage_counts_and_real_tokens(archon):
    llm = archon(**ALL_KEYS)
    await ask(llm, "hello")
    await ask(llm, "hello", mode="complex")
    s = snap()
    assert s["gemini"]["requests_used"] == 1 and s["gemini"]["tokens_in"] == 11 and s["gemini"]["tokens_out"] == 5
    assert s["groq"]["requests_used"] == 1 and s["groq"]["tokens_in"] == 40 and s["groq"]["tokens_out"] == 7
    assert s["groq"]["reported"]["remaining_requests"] == 950           # headers captured
    assert s["groq"]["tokens_remaining"] == 200000 - 47                # groq has a token limit
    assert s["gemini"]["requests_remaining"] == 199


async def test_failover_order_and_cooldown(archon):
    # primary is rate limited -> secondary answers; primary is then skipped without being called
    llm = archon(**K(GEMINI_API_KEY="", ROLE_PRIMARY="groq", ROLE_SECONDARY="nvidia",
                   ROLE_FALLBACK1="openrouter", ROLE_FALLBACK2="gemini", GROQ_API_KEY="limited-groq"))
    fake_provider.CALLS.clear()
    out = await ask(llm, "hello")
    assert "good-nv" in out
    assert fake_provider.CALLS == ["limited-groq", "good-nv"]
    assert snap()["groq"]["status"] == "cooling_down"
    fake_provider.CALLS.clear()
    await ask(llm, "hello again")
    assert "limited-groq" not in fake_provider.CALLS


async def test_slow_provider_is_skipped(archon):
    llm = archon(**K(GROQ_API_KEY="slow-groq", ROLE_PRIMARY="groq", ROLE_SECONDARY="nvidia", ROLE_FALLBACK2="gemini"))
    out = await ask(llm, "hello")
    assert "good-nv" in out and snap()["groq"]["status"] == "cooling_down"


async def test_near_limit_goes_to_reserve_and_exhausted_is_never_used(archon):
    llm = archon(**K(GEMINI_DAILY_REQUEST_LIMIT="10", GROQ_DAILY_REQUEST_LIMIT="10"))
    from app.usage import tracker
    tracker.state["gemini"].requests = 9          # 90% -> reserve
    assert "good-groq" in await ask(llm, "hello")  # simple task, but primary is held back
    tracker.state["groq"].requests = 10            # secondary exhausted too
    assert snap()["groq"]["status"] == "exhausted"
    assert "good-nv" in await ask(llm, "hello")    # fallback1 before touching the reserve
    tracker.state["nvidia"].requests = 0
    tracker.state["gemini"].requests = 10
    tracker.state["openrouter"].requests = 50
    tracker.state["nvidia"].cooldown_until = 0
    fake_provider.CALLS.clear()
    out = await ask(llm, "hello")                  # nvidia still ready
    assert "good-nv" in out


async def test_everything_exhausted_gives_friendly_message_and_calls_nothing(archon):
    llm = archon(**K(GEMINI_DAILY_REQUEST_LIMIT="1", GROQ_DAILY_REQUEST_LIMIT="1",
                 NVIDIA_DAILY_REQUEST_LIMIT="1", OPENROUTER_DAILY_REQUEST_LIMIT="1"))
    from app.errors import LLMError
    from app.usage import tracker
    for st in tracker.state.values():
        st.requests = 1
    fake_provider.CALLS.clear()
    with pytest.raises(LLMError) as e:
        await ask(llm, "hello")
    assert "free AI quota" in str(e.value) and fake_provider.CALLS == []


async def test_per_minute_limit(archon):
    llm = archon(**K(GEMINI_REQUESTS_PER_MINUTE="2"))
    await ask(llm, "one"); await ask(llm, "two")
    assert snap()["gemini"]["status"] == "rate_limited"
    assert "good-groq" in await ask(llm, "three")   # switched before ever hitting a 429


async def test_paid_openrouter_model_is_blocked(archon):
    llm = archon(**K(OPENROUTER_MODEL="meta/llama-3.3-70b-instruct"))
    s = snap()["openrouter"]
    assert s["status"] == "blocked" and ":free" in s["status_reason"]


async def test_missing_keys_listed_but_unused(archon):
    llm = archon(GROQ_API_KEY="good-groq")
    s = snap()
    assert s["gemini"]["status"] == "no_key" and s["nvidia"]["status"] == "no_key"
    assert "good-groq" in await ask(llm, "hello")


async def test_provider_reported_empty_sets_cooldown_from_reset_header(archon):
    llm = archon(**K(GROQ_API_KEY="empty-groq"))
    await ask(llm, "hello", mode="complex")
    s = snap()["groq"]
    assert s["status"] == "cooling_down" and 120 < s["available_at"] - __import__("time").time() <= 151


async def test_persistence_and_daily_reset(archon, tmp_path):
    llm = archon(**ALL_KEYS)
    await ask(llm, "hello")
    llm2 = archon(**K(USAGE_FILE=str(tmp_path / "usage.json")))
    assert snap()["gemini"]["requests_used"] == 1                      # survived a "restart"
    from app.usage import tracker
    tracker.state["gemini"].day = "2000-01-01"                         # pretend it's a new quota day
    assert snap()["gemini"]["requests_used"] == 0


async def test_reset_time_is_midnight_in_provider_timezone(archon):
    archon(**ALL_KEYS)
    from datetime import datetime
    from zoneinfo import ZoneInfo
    s = snap()
    local = datetime.fromtimestamp(s["gemini"]["resets_at"], ZoneInfo("America/Los_Angeles"))
    assert (local.hour, local.minute) == (0, 0)
    assert datetime.fromtimestamp(s["groq"]["resets_at"], ZoneInfo("UTC")).hour == 0


async def test_api_key_never_appears_in_usage(archon):
    llm = archon(**K(GROQ_API_KEY="limited-SECRETKEY123", ROLE_PRIMARY="groq", ROLE_SECONDARY="gemini"))
    await ask(llm, "hello")
    from app.usage import tracker
    assert "SECRETKEY123" not in str(tracker.snapshot())


# ---- per-minute token limit -------------------------------------------------
async def test_tokens_per_minute_blocks_then_frees(archon):
    import time
    archon(**K(GEMINI_TOKENS_PER_MINUTE="1000"))
    from app.usage import tracker
    tracker.record_tokens("gemini", 700, 200)                      # 900 of 1000 used this minute
    assert tracker.availability("gemini", 50).status == "ready"
    av = tracker.availability("gemini", 200)                       # would go over
    assert av.status == "rate_limited" and "token" in av.reason
    assert 55 <= av.available_at - time.time() <= 61
    tracker.state["gemini"].tok_recent[0] = (time.time() - 61, 900)  # the old usage ages out
    assert tracker.availability("gemini", 200).status == "ready"


async def test_router_skips_provider_whose_minute_budget_cannot_fit_the_prompt(archon):
    llm = archon(**K(GEMINI_TOKENS_PER_MINUTE="100"))
    out = await ask(llm, "hello " * 400)                           # ~600 tokens, bigger than 100/min
    assert "good-groq" in out and "gemini" not in out
    from app.usage import tracker
    assert "larger" in tracker.availability("gemini", 600).reason      # a per-request verdict...
    assert snap()["gemini"]["status"] == "ready"                       # ...not a standing state for the dashboard


async def test_snapshot_exposes_minute_limits_and_unset_flag(archon):
    archon(**K(GEMINI_TOKENS_PER_MINUTE="250000", GEMINI_REQUESTS_PER_MINUTE="15"))
    from app.usage import tracker
    tracker.record_tokens("gemini", 1000, 500)
    s = snap()
    g = s["gemini"]
    assert g["tokens_per_minute_limit"] == 250000 and g["tokens_last_minute"] == 1500
    assert g["tokens_minute_remaining"] == 248500 and g["requests_per_minute_limit"] == 15
    assert g["tokens_limit"] is None and g["token_limit_unset"] is False   # no daily bar for Gemini
    assert s["nvidia"]["token_limit_unset"] is True                        # nothing set: card must say so
    assert s["groq"]["tokens_per_minute_limit"] == 8000 and s["groq"]["tokens_limit"] == 200000


async def test_blank_limit_lines_in_env_use_defaults(archon):
    archon(**K(GEMINI_REQUESTS_PER_MINUTE="", GEMINI_DAILY_REQUEST_LIMIT="", GEMINI_TOKENS_PER_MINUTE=" ", GEMINI_RESET_TZ=""))
    g = snap()["gemini"]
    assert g["requests_per_minute_limit"] == 10 and g["requests_limit"] == 200 and g["tokens_per_minute_limit"] is None
    assert g["reset_tz"] == "America/Los_Angeles"


async def test_two_settings_on_one_line_gives_a_clear_error(archon):
    import pytest
    with pytest.raises(RuntimeError, match="whole number.*own line"):
        archon(**K(GEMINI_TOKENS_PER_MINUTE="250000GEMINI_MODEL=gemini-3.5-flash-lite"))
