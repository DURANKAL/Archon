"""SQLAlchemy models. 0001_initial creates the same tables by hand (plus the FTS5 index and triggers)."""

import uuid
from datetime import datetime, timezone

from sqlalchemy import (
    CheckConstraint, Float, ForeignKey, Index, Integer, Text, UniqueConstraint, text,
)
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column

DEFAULT_TITLE = "New conversation"


def new_id() -> str:
    return str(uuid.uuid4())


def now_iso() -> str:
    """UTC time as ISO-8601 text with milliseconds, ending in Z."""
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%S.%f")[:-3] + "Z"


class Base(DeclarativeBase):
    pass


class Conversation(Base):
    __tablename__ = "conversations"
    __table_args__ = (Index("ix_conversations_updated_at", text("updated_at DESC")),)

    id: Mapped[str] = mapped_column(Text, primary_key=True, default=new_id)
    title: Mapped[str] = mapped_column(Text, nullable=False, default=DEFAULT_TITLE)
    created_at: Mapped[str] = mapped_column(Text, nullable=False, default=now_iso)
    updated_at: Mapped[str] = mapped_column(Text, nullable=False, default=now_iso)
    archived_at: Mapped[str | None] = mapped_column(Text)


class Message(Base):
    __tablename__ = "messages"
    __table_args__ = (
        CheckConstraint("role IN ('user', 'assistant')", name="ck_messages_role"),
        CheckConstraint("status IN ('streaming', 'complete', 'error', 'stopped')", name="ck_messages_status"),
        CheckConstraint(
            "role = 'assistant' OR (status = 'complete' AND reply_to_id IS NULL)",
            name="ck_messages_user_shape",
        ),
        UniqueConstraint("conversation_id", "seq", name="uq_messages_conversation_seq"),
        UniqueConstraint("conversation_id", "client_id", name="uq_messages_conversation_client"),
        Index("ix_messages_reply_to_id", "reply_to_id"),
        # At most one live reply per conversation.
        Index("ux_messages_one_streaming", "conversation_id", unique=True, sqlite_where=text("status = 'streaming'")),
        {"sqlite_autoincrement": True},
    )

    # Integer key = FTS5 rowid. It never changes, even after VACUUM. The public ID is `id`.
    internal_id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    id: Mapped[str] = mapped_column(Text, nullable=False, unique=True, default=new_id)
    conversation_id: Mapped[str] = mapped_column(
        Text, ForeignKey("conversations.id", ondelete="CASCADE", name="fk_messages_conversation_id_conversations"),
        nullable=False,
    )
    seq: Mapped[int] = mapped_column(Integer, nullable=False)
    client_id: Mapped[str | None] = mapped_column(Text)
    reply_to_id: Mapped[str | None] = mapped_column(
        Text, ForeignKey("messages.id", ondelete="CASCADE", name="fk_messages_reply_to_id_messages")
    )
    role: Mapped[str] = mapped_column(Text, nullable=False)
    content: Mapped[str] = mapped_column(Text, nullable=False, default="", server_default="")
    status: Mapped[str] = mapped_column(Text, nullable=False)
    error: Mapped[str | None] = mapped_column(Text)
    provider: Mapped[str | None] = mapped_column(Text)
    model: Mapped[str | None] = mapped_column(Text)
    tokens_in: Mapped[int | None] = mapped_column(Integer)
    tokens_out: Mapped[int | None] = mapped_column(Integer)
    created_at: Mapped[str] = mapped_column(Text, nullable=False, default=now_iso)
    updated_at: Mapped[str] = mapped_column(Text, nullable=False, default=now_iso)
    completed_at: Mapped[str | None] = mapped_column(Text)


class Device(Base):
    __tablename__ = "devices"

    id: Mapped[str] = mapped_column(Text, primary_key=True, default=new_id)
    name: Mapped[str] = mapped_column(Text, nullable=False)
    token_hash: Mapped[str] = mapped_column(Text, nullable=False, unique=True)
    user_agent: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[str] = mapped_column(Text, nullable=False, default=now_iso)
    last_seen_at: Mapped[str | None] = mapped_column(Text)
    expires_at: Mapped[str] = mapped_column(Text, nullable=False)
    revoked_at: Mapped[str | None] = mapped_column(Text)


class PairingCode(Base):
    __tablename__ = "pairing_codes"

    id: Mapped[str] = mapped_column(Text, primary_key=True, default=new_id)
    code_hash: Mapped[str] = mapped_column(Text, nullable=False, unique=True)
    created_at: Mapped[str] = mapped_column(Text, nullable=False, default=now_iso)
    expires_at: Mapped[str] = mapped_column(Text, nullable=False)
    used_at: Mapped[str | None] = mapped_column(Text)
    device_id: Mapped[str | None] = mapped_column(
        Text, ForeignKey("devices.id", ondelete="SET NULL", name="fk_pairing_codes_device_id_devices")
    )


class Memory(Base):
    __tablename__ = "memories"
    __table_args__ = (
        CheckConstraint("kind IN ('preference', 'fact', 'project', 'other')", name="ck_memories_kind"),
        CheckConstraint("status IN ('candidate', 'active', 'rejected', 'archived')", name="ck_memories_status"),
        CheckConstraint("confidence IS NULL OR (confidence >= 0 AND confidence <= 1)", name="ck_memories_confidence"),
        Index("ix_memories_status", "status"),
    )

    id: Mapped[str] = mapped_column(Text, primary_key=True, default=new_id)
    text: Mapped[str] = mapped_column(Text, nullable=False)
    kind: Mapped[str] = mapped_column(Text, nullable=False, default="other", server_default="other")
    status: Mapped[str] = mapped_column(Text, nullable=False, default="candidate", server_default="candidate")
    confidence: Mapped[float | None] = mapped_column(Float)
    source_conversation_id: Mapped[str | None] = mapped_column(
        Text, ForeignKey("conversations.id", ondelete="SET NULL", name="fk_memories_source_conversation_id_conversations")
    )
    source_message_id: Mapped[str | None] = mapped_column(
        Text, ForeignKey("messages.id", ondelete="SET NULL", name="fk_memories_source_message_id_messages")
    )
    created_at: Mapped[str] = mapped_column(Text, nullable=False, default=now_iso)
    updated_at: Mapped[str] = mapped_column(Text, nullable=False, default=now_iso)
    last_confirmed_at: Mapped[str | None] = mapped_column(Text)


class Event(Base):
    """Change log. No foreign keys, so rows survive deletes. Clients refetch the entity named here."""
    __tablename__ = "events"
    __table_args__ = (Index("ix_events_created_at", "created_at"), {"sqlite_autoincrement": True})

    seq: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    type: Mapped[str] = mapped_column(Text, nullable=False)
    entity_id: Mapped[str] = mapped_column(Text, nullable=False)
    conversation_id: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[str] = mapped_column(Text, nullable=False, default=now_iso)


class Setting(Base):
    __tablename__ = "settings"

    key: Mapped[str] = mapped_column(Text, primary_key=True)
    value: Mapped[str | None] = mapped_column(Text)
