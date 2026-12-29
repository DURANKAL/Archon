import asyncio
import json
import logging

from fastapi import APIRouter, HTTPException, Query
from fastapi.responses import StreamingResponse

from app import generation, store
from app.schemas import ConversationCreate, ConversationUpdate, ImportRequest, SendMessageRequest

router = APIRouter(prefix="/api", tags=["conversations"])
log = logging.getLogger("archon.conversations")


def _sse(payload: dict | str) -> str:
    data = payload if isinstance(payload, str) else json.dumps(payload)
    return f"data: {data}\n\n"


# ---- conversations ---------------------------------------------------------
@router.get("/conversations")
def list_conversations(include_archived: bool = False):
    return store.list_conversations(include_archived)


@router.post("/conversations", status_code=201)
def create_conversation(req: ConversationCreate | None = None):
    return store.create_conversation(req.title if req else None)


@router.get("/conversations/{conversation_id}")
def get_conversation(conversation_id: str):
    return store.get_conversation(conversation_id)


@router.patch("/conversations/{conversation_id}")
def update_conversation(conversation_id: str, req: ConversationUpdate):
    return store.update_conversation(conversation_id, req.title, req.archived)


@router.delete("/conversations/{conversation_id}", status_code=204)
async def delete_conversation(conversation_id: str):
    await generation.stop_conversation(conversation_id)
    await asyncio.to_thread(store.delete_conversation, conversation_id)


@router.post("/conversations/{conversation_id}/clear")
async def clear_conversation(conversation_id: str):
    await generation.stop_conversation(conversation_id)
    return await asyncio.to_thread(store.clear_conversation, conversation_id)


# ---- sending, attaching, stopping -----------------------------------------------
@router.post("/conversations/{conversation_id}/messages", status_code=202)
async def send_message(conversation_id: str, req: SendMessageRequest):
    """Store the user message, start the reply as a server task, and return both message IDs at once."""
    if not req.content.strip():
        raise HTTPException(status_code=422, detail="The message must not be empty.")
    turn = await asyncio.to_thread(store.create_turn, conversation_id, req.client_id, req.content)
    if turn["created"]:
        generation.start(turn["assistant"]["id"], conversation_id, turn["history"], req.mode)
    return {"user_message": turn["user"], "assistant_message": turn["assistant"], "created": turn["created"]}


@router.get("/messages/{message_id}")
async def get_message(message_id: str):
    return await asyncio.to_thread(store.get_message, message_id)


@router.get("/messages/{message_id}/stream")
async def stream_message(message_id: str):
    """Follow a reply: the text so far, then live tokens. Disconnecting never stops the reply."""
    await asyncio.to_thread(store.get_message, message_id)  # 404 before the stream starts

    async def events():
        gen = generation.get(message_id)
        if gen is None:  # already finished (or never started): send what is stored
            msg = await asyncio.to_thread(store.get_message, message_id)
            yield _sse({"snapshot": msg["content"], "status": msg["status"]})
            if msg["status"] == "error" and msg["error"]:
                yield _sse({"error": msg["error"]})
            yield _sse("[DONE]")
            return
        async for item in gen.subscribe():
            kind = item[0]
            if kind == "snapshot":
                yield _sse({"snapshot": item[1], "status": "streaming"})
            elif kind == "token":
                yield _sse({"token": item[1]})
            elif kind == "ping":
                yield ": ping\n\n"
            else:  # end
                _, status, error = item
                if error:
                    yield _sse({"error": error})
                yield _sse({"status": status})
                yield _sse("[DONE]")

    return StreamingResponse(
        events(), media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )


@router.post("/messages/{message_id}/stop")
async def stop_message(message_id: str):
    await generation.stop(message_id)
    return await asyncio.to_thread(store.get_message, message_id)


# ---- search ----------------------------------------------------------------
@router.get("/search")
def search(q: str = Query(min_length=1, max_length=200), limit: int = Query(20, ge=1, le=100)):
    """Full-text search over finished messages. Matched words are wrapped in [square brackets]."""
    return store.search_messages(q, limit)


# ---- import of old browser history (Phase 4.6) -------------------------------------
@router.post("/import/conversations")
async def import_conversations(req: ImportRequest):
    """Bring chats saved in this browser's localStorage onto the server. Repeating it is safe."""
    chats = [c.model_dump() for c in req.conversations]
    return await asyncio.to_thread(store.import_conversations, chats)
