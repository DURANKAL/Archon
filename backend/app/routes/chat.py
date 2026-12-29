import asyncio
import json
import logging

from fastapi import APIRouter, HTTPException
from fastapi.responses import StreamingResponse

from app.errors import LLMError
from app.llm import llm_stream
from app.schemas import ChatMessage, ChatRequest

router = APIRouter(prefix="/api", tags=["chat"])
log = logging.getLogger("archon.chat")


def sse(payload: dict | str) -> str:
    data = payload if isinstance(payload, str) else json.dumps(payload)
    return f"data: {data}\n\n"


async def reply_stream(messages: list[ChatMessage], mode: str = "auto"):
    try:
        async for token in llm_stream(messages, mode):
            yield sse({"token": token})
        yield sse("[DONE]")
    except asyncio.CancelledError:
        log.info("client disconnected mid-stream")
        raise
    except LLMError as exc:
        yield sse({"error": str(exc)})
    except Exception:
        log.exception("stream failed")
        yield sse({"error": "Something went wrong while generating the reply."})


@router.post("/chat")
async def chat(req: ChatRequest):
    last = req.messages[-1]
    if last.role != "user" or not last.content.strip():
        raise HTTPException(status_code=422, detail="The last message must be a non-empty user message.")

    log.info("chat request: %d messages", len(req.messages))
    return StreamingResponse(
        reply_stream(req.messages, req.mode),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )