from collections.abc import AsyncIterator

from openai import AsyncOpenAI

from app import config
from app.schemas import ChatMessage
from app.usage import StreamReport, tracker

_clients: dict[str, AsyncOpenAI] = {}


def _client(name: str) -> AsyncOpenAI:
    if name not in _clients:
        spec = config.OPENAI_COMPAT[name]
        _clients[name] = AsyncOpenAI(
            api_key=spec["api_key"],
            base_url=spec["base_url"],
            timeout=config.REQUEST_TIMEOUT_SECONDS,
            max_retries=0,  # the SDK retries silently by default, which hides delays; llm.py handles failover
        )
    return _clients[name]


async def stream(name: str, messages: list[ChatMessage], report: StreamReport) -> AsyncIterator[str]:
    """One attempt at streaming a reply from the named provider."""
    spec = config.OPENAI_COMPAT[name]
    payload = [{"role": "system", "content": config.SYSTEM_PROMPT}]
    payload += [{"role": m.role, "content": m.content} for m in messages]

    # Groq's gpt-oss models always reason before answering. "low" keeps that short, which saves
    # time and the small free-tier tokens-per-minute budget (about 8K).
    extra_body = {"reasoning_effort": "low"} if name == "groq" and "gpt-oss" in spec["model"] else None

    # with_raw_response lets us read the quota headers (e.g. Groq's x-ratelimit-*) as well as the stream.
    raw = await _client(name).chat.completions.with_raw_response.create(
        model=spec["model"],
        messages=payload,
        temperature=0.7,
        stream=True,
        extra_body=extra_body,
    )
    tracker.record_headers(name, raw.headers)
    response = raw.parse()

    async for chunk in response:
        usage = getattr(chunk, "usage", None) or (getattr(chunk, "x_groq", None) and getattr(chunk.x_groq, "usage", None))
        if usage and getattr(usage, "prompt_tokens", None) is not None:
            report.tokens_in = usage.prompt_tokens
            report.tokens_out = getattr(usage, "completion_tokens", None)
        if chunk.choices:
            text = chunk.choices[0].delta.content
            if text:
                yield text