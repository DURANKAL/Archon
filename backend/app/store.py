"""Database operations for conversations, messages and search.

Every function opens its own short session (see database/engine.py), so they are safe to call from
a threadpool or through asyncio.to_thread. Each change also writes its event in the same transaction.
Functions return plain dicts, never ORM objects, so nothing leaks out of a closed session.
"""

import re
import uuid
from datetime import datetime, timezone

from sqlalchemy import and_, delete, func, or_, select, text, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app import config
from app.database.engine import session_scope
from app.database.events import add_event, prune_events
from app.database.models import DEFAULT_TITLE, Conversation, Message, now_iso
from app.schemas import ChatMessage


class NotFound(Exception):
    """The conversation or message does not exist."""


class Conflict(Exception):
    """The request clashes with the current state (for example, a reply is already streaming)."""


# ---- views ---------------------------------------------------------------
def conversation_view(c: Conversation) -> dict:
    return {
        "id": c.id, "title": c.title, "created_at": c.created_at,
        "updated_at": c.updated_at, "archived_at": c.archived_at,
    }


def message_view(m: Message) -> dict:
    return {
        "id": m.id, "conversation_id": m.conversation_id, "seq": m.seq, "client_id": m.client_id,
        "reply_to_id": m.reply_to_id, "role": m.role, "content": m.content, "status": m.status,
        "error": m.error, "provider": m.provider, "model": m.model,
        "tokens_in": m.tokens_in, "tokens_out": m.tokens_out,
        "created_at": m.created_at, "updated_at": m.updated_at, "completed_at": m.completed_at,
    }


def _conversation(s: Session, conversation_id: str) -> Conversation:
    conv = s.get(Conversation, conversation_id)
    if conv is None:
        raise NotFound("Conversation not found.")
    return conv


def _title_from(content: str) -> str:
    one_line = " ".join(content.split())
    return one_line[:60] + ("…" if len(one_line) > 60 else "")


# ---- conversations ---------------------------------------------------------
def list_conversations(include_archived: bool = False) -> list[dict]:
    with session_scope() as s:
        q = select(Conversation).order_by(Conversation.updated_at.desc())
        if not include_archived:
            q = q.where(Conversation.archived_at.is_(None))
        return [conversation_view(c) for c in s.scalars(q)]


def create_conversation(title: str | None = None) -> dict:
    with session_scope() as s:
        conv = Conversation(title=(title or "").strip() or DEFAULT_TITLE)
        s.add(conv)
        s.flush()
        add_event(s, "conversation.created", conv.id, conv.id)
        return conversation_view(conv)


def get_conversation(conversation_id: str) -> dict:
    """The conversation with all of its messages, in order."""
    with session_scope() as s:
        conv = _conversation(s, conversation_id)
        msgs = s.scalars(select(Message).where(Message.conversation_id == conversation_id).order_by(Message.seq))
        return {**conversation_view(conv), "messages": [message_view(m) for m in msgs]}


def update_conversation(conversation_id: str, title: str | None = None, archived: bool | None = None) -> dict:
    with session_scope() as s:
        conv = _conversation(s, conversation_id)
        if title is not None:
            conv.title = title.strip() or DEFAULT_TITLE
        if archived is not None:
            conv.archived_at = now_iso() if archived else None
        add_event(s, "conversation.updated", conv.id, conv.id)
        return conversation_view(conv)


def delete_conversation(conversation_id: str) -> None:
    """Messages cascade and the search index is cleaned by trigger. Memories stay (source set to null)."""
    with session_scope() as s:
        conv = _conversation(s, conversation_id)
        s.execute(delete(Conversation).where(Conversation.id == conv.id))
        add_event(s, "conversation.deleted", conversation_id, conversation_id)


def clear_conversation(conversation_id: str) -> dict:
    with session_scope() as s:
        conv = _conversation(s, conversation_id)
        s.execute(delete(Message).where(Message.conversation_id == conversation_id))
        conv.title = DEFAULT_TITLE
        conv.updated_at = now_iso()
        add_event(s, "conversation.updated", conv.id, conv.id)
        return conversation_view(conv)


# ---- messages --------------------------------------------------------------
def get_message(message_id: str) -> dict:
    with session_scope() as s:
        m = s.scalar(select(Message).where(Message.id == message_id))
        if m is None:
            raise NotFound("Message not found.")
        return message_view(m)


def conversation_of_message(message_id: str) -> str:
    with session_scope() as s:
        conv_id = s.scalar(select(Message.conversation_id).where(Message.id == message_id))
        if conv_id is None:
            raise NotFound("Message not found.")
        return conv_id


def build_history(s: Session, conversation_id: str) -> list[ChatMessage]:
    """What the model sees: complete and stopped messages that have text, oldest first.

    A user message is left out together with its reply when that reply failed, or was stopped
    before it produced any text, so a failed attempt never makes the next request longer.
    The router trims the result to MAX_HISTORY_MESSAGES.
    """
    failed_replies = select(Message.reply_to_id).where(
        Message.conversation_id == conversation_id,
        Message.role == "assistant",
        Message.reply_to_id.is_not(None),
        or_(Message.status == "error", and_(Message.status == "stopped", Message.content == "")),
    )
    skip_user_ids = set(s.scalars(failed_replies))
    rows = s.scalars(
        select(Message)
        .where(
            Message.conversation_id == conversation_id,
            Message.status.in_(("complete", "stopped")),
            Message.content != "",
        )
        .order_by(Message.seq.desc())
        .limit(config.MAX_HISTORY_MESSAGES * 3 + 10)
    ).all()
    rows.reverse()
    return [ChatMessage(role=m.role, content=m.content) for m in rows if m.id not in skip_user_ids]


def create_turn(conversation_id: str, client_id: str | None, content: str) -> dict:
    """Store a user message and an empty streaming reply in one transaction, and build the history.

    Returns {"user", "assistant", "history", "created"}. If client_id was already used in this
    conversation, nothing is created and the earlier user message and reply are returned (created=False).
    Raises Conflict if a reply is already streaming in this conversation.
    """
    with session_scope() as s:
        conv = _conversation(s, conversation_id)

        if client_id:
            existing = s.scalar(
                select(Message).where(Message.conversation_id == conversation_id, Message.client_id == client_id)
            )
            if existing is not None:
                reply = s.scalar(select(Message).where(Message.reply_to_id == existing.id))
                return {
                    "user": message_view(existing),
                    "assistant": message_view(reply) if reply else None,
                    "history": [],
                    "created": False,
                }

        if s.scalar(
            select(Message.id).where(Message.conversation_id == conversation_id, Message.status == "streaming")
        ):
            raise Conflict("A reply is still being written in this conversation.")

        last_seq = s.scalar(select(func.max(Message.seq)).where(Message.conversation_id == conversation_id)) or 0
        now = now_iso()
        user = Message(
            conversation_id=conversation_id, seq=last_seq + 1, client_id=client_id, role="user",
            content=content, status="complete", created_at=now, updated_at=now, completed_at=now,
        )
        s.add(user)
        s.flush()
        assistant = Message(
            conversation_id=conversation_id, seq=last_seq + 2, role="assistant", content="",
            status="streaming", reply_to_id=user.id, created_at=now, updated_at=now,
        )
        s.add(assistant)
        try:
            s.flush()
        except IntegrityError as exc:  # the one-streaming-reply index caught a race
            raise Conflict("A reply is still being written in this conversation.") from exc

        conv.updated_at = now
        add_event(s, "message.created", user.id, conversation_id)
        add_event(s, "message.created", assistant.id, conversation_id)
        if last_seq == 0 and conv.title == DEFAULT_TITLE:
            conv.title = _title_from(content) or DEFAULT_TITLE
            add_event(s, "conversation.updated", conversation_id, conversation_id)

        history = build_history(s, conversation_id)
        return {
            "user": message_view(user), "assistant": message_view(assistant),
            "history": history, "created": True,
        }


def save_partial(message_id: str, content: str, provider: str | None, model: str | None) -> None:
    """Periodic save while a reply streams. Writes no event and does not touch the search index."""
    with session_scope() as s:
        s.execute(
            update(Message)
            .where(Message.id == message_id, Message.status == "streaming")
            .values(content=content, provider=provider, model=model, updated_at=now_iso())
        )


def finalize_message(
    message_id: str, content: str, status: str, error: str | None,
    provider: str | None, model: str | None, tokens_in: int | None, tokens_out: int | None,
) -> None:
    """Write the final state of a reply, bump the conversation and write the event, all in one transaction."""
    with session_scope() as s:
        m = s.scalar(select(Message).where(Message.id == message_id))
        if m is None:  # the conversation was deleted or cleared while the reply was running
            return
        now = now_iso()
        m.content, m.status, m.error = content, status, error
        m.provider, m.model, m.tokens_in, m.tokens_out = provider, model, tokens_in, tokens_out
        m.updated_at = m.completed_at = now
        s.execute(update(Conversation).where(Conversation.id == m.conversation_id).values(updated_at=now))
        add_event(s, "message.updated", m.id, m.conversation_id)


def recover_interrupted() -> int:
    """At startup: a reply still marked streaming was cut off by a restart. Keep its text, mark it as an error."""
    with session_scope() as s:
        rows = s.scalars(select(Message).where(Message.status == "streaming")).all()
        now = now_iso()
        for m in rows:
            m.status, m.error = "error", "Interrupted by a restart"
            m.updated_at = m.completed_at = now
            add_event(s, "message.updated", m.id, m.conversation_id)
        return len(rows)


def prune_old_events() -> int:
    with session_scope() as s:
        return prune_events(s, config.EVENT_RETENTION_DAYS)


# ---- search ----------------------------------------------------------------
def _fts_query(q: str) -> str | None:
    """Turn what the user typed into a safe FTS5 query: quoted words, the last one as a prefix."""
    words = re.findall(r"\w+", q, flags=re.UNICODE)[:12]
    if not words:
        return None
    parts = [f'"{w}"' for w in words[:-1]] + [f'"{words[-1]}"*']
    return " ".join(parts)


def search_messages(q: str, limit: int = 20) -> list[dict]:
    query = _fts_query(q)
    if query is None:
        return []
    with session_scope() as s:
        rows = s.execute(
            text(
                """
                SELECT m.id AS message_id, m.conversation_id, m.role, m.created_at, c.title,
                       snippet(messages_fts, 0, '[', ']', '…', 12) AS snippet
                FROM messages_fts
                JOIN messages m ON m.internal_id = messages_fts.rowid
                JOIN conversations c ON c.id = m.conversation_id
                WHERE messages_fts MATCH :q
                ORDER BY messages_fts.rank
                LIMIT :limit
                """
            ),
            {"q": query, "limit": max(1, min(limit, 100))},
        )
        return [dict(r._mapping) for r in rows]


# ---- import of old browser history -------------------------------------------------------------
def _iso_from_ms(value, fallback: str) -> str:
    """Old clients stored milliseconds since 1970. Anything unreadable, ancient or in the future uses the fallback."""
    try:
        dt = datetime.fromtimestamp(float(value) / 1000.0, timezone.utc)
    except (TypeError, ValueError, OverflowError, OSError):
        return fallback
    if dt.year < 2000 or dt > datetime.now(timezone.utc):
        return fallback
    return dt.strftime("%Y-%m-%dT%H:%M:%S.%f")[:-3] + "Z"


def import_conversations(chats: list[dict]) -> dict:
    """Turn old localStorage chats into conversations. Safe to run twice.

    Every imported message gets client_id "ls:<old id>". A chat whose first message key already exists
    is skipped, so importing the same browser again never duplicates anything. Replies the old client
    flagged as errors become status "error"; replies with no text become "stopped". The search index is
    kept up to date by the insert trigger. One conversation.created event is written per chat.
    """
    imported = skipped = message_count = 0
    with session_scope() as s:
        for chat in chats:
            rows = [m for m in chat.get("messages", []) if m.get("role") in ("user", "assistant")]
            old_chat_id = chat.get("id") or uuid.uuid4().hex[:8]
            if not rows:
                skipped += 1
                continue

            keys: list[str] = []
            for i, m in enumerate(rows):
                key = f"ls:{m.get('id') or f'{old_chat_id}-{i}'}"[:100]
                if key in keys:  # unique per conversation: a repeated old id gets its position added
                    key = f"{key[:90]}-{i}"
                keys.append(key)
            if s.scalar(select(Message.id).where(Message.client_id == keys[0]).limit(1)) is not None:
                skipped += 1
                continue

            now = now_iso()
            created = _iso_from_ms(chat.get("created_at"), now)
            conv = Conversation(
                id=str(uuid.uuid4()),
                title=(chat.get("title") or "").strip()[:200] or DEFAULT_TITLE,
                created_at=created, updated_at=created,
            )
            s.add(conv)
            s.flush()

            last_user_id: str | None = None
            last_time = created
            for i, m in enumerate(rows):
                ts = _iso_from_ms(m.get("ts"), last_time)
                last_time = max(last_time, ts)
                msg_id = str(uuid.uuid4())
                text_ = m.get("content") or ""
                if m["role"] == "user":
                    s.add(Message(
                        id=msg_id, conversation_id=conv.id, seq=i + 1, client_id=keys[i], role="user",
                        content=text_, status="complete", created_at=ts, updated_at=ts, completed_at=ts,
                    ))
                    last_user_id = msg_id
                    continue
                error = None
                if m.get("error"):
                    status, content = "error", ""
                    error = re.sub(r"^\s*\*\*Error:\*\*\s*", "", text_).strip()[:500] or "Failed in an earlier version."
                elif not text_.strip():
                    status, content = "stopped", ""
                else:
                    status, content = "complete", text_
                s.add(Message(
                    id=msg_id, conversation_id=conv.id, seq=i + 1, client_id=keys[i], role="assistant",
                    content=content, status=status, error=error, reply_to_id=last_user_id,
                    created_at=ts, updated_at=ts, completed_at=ts,
                ))
            conv.updated_at = max(created, last_time)
            s.flush()
            add_event(s, "conversation.created", conv.id, conv.id)
            imported += 1
            message_count += len(rows)
    return {"imported": imported, "skipped": skipped, "messages": message_count}
