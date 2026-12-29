import logging
from collections.abc import AsyncIterator

from google import genai
from google.genai import types

from app import config
from app.errors import LLMError
from app.schemas import ChatMessage
from app.usage import StreamReport

log = logging.getLogger("archon.gemini")

_client: genai.Client | None = None


def get_client() -> genai.Client:
    global _client
    if _client is None:
        if not config.GEMINI_API_KEY:
            raise LLMError("The Gemini API key is missing. Add GEMINI_API_KEY to backend/.env.")
        _client = genai.Client(
            api_key=config.GEMINI_API_KEY,
            http_options=types.HttpOptions(timeout=int(config.REQUEST_TIMEOUT_SECONDS * 1000)),
        )
    return _client


def to_contents(messages: list[ChatMessage]) -> list[types.Content]:
    """Convert our messages to Gemini's format ('assistant' is called 'model')."""
    contents: list[types.Content] = []
    for m in messages:
        role = "user" if m.role == "user" else "model"
        if not contents and role == "model":
            continue  # Gemini expects the conversation to start with the user
        contents.append(types.Content(role=role, parts=[types.Part.from_text(text=m.content)]))
    return contents


async def stream(messages: list[ChatMessage], report: StreamReport) -> AsyncIterator[str]:
    """One attempt at streaming a reply. Any failure is raised; llm.py decides what to do."""
    contents = to_contents(messages)
    if not contents:
        raise LLMError("There is no user message to answer.")

    thinking = (
        types.ThinkingConfig(thinking_level=config.GEMINI_THINKING_LEVEL.upper())
        if config.GEMINI_THINKING_LEVEL
        else None
    )
    cfg = types.GenerateContentConfig(
        system_instruction=config.SYSTEM_PROMPT,
        temperature=0.7,
        thinking_config=thinking,
    )

    response = await get_client().aio.models.generate_content_stream(
        model=config.GEMINI_MODEL, contents=contents, config=cfg
    )
    async for chunk in response:
        meta = getattr(chunk, "usage_metadata", None)
        if meta and getattr(meta, "prompt_token_count", None) is not None:
            # total includes "thinking" tokens, which also count against the quota
            total = getattr(meta, "total_token_count", None) or 0
            report.tokens_in = meta.prompt_token_count
            report.tokens_out = max(0, total - meta.prompt_token_count)
        if chunk.text:
            yield chunk.text