"""initial schema: conversations, messages (+FTS5), devices, pairing codes, memories, events, settings

Revision ID: 0001_initial
Revises:
Create Date: 2026-11-24
"""
from alembic import op
import sqlalchemy as sa

revision = "0001_initial"
down_revision = None
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "conversations",
        sa.Column("id", sa.Text(), nullable=False),
        sa.Column("title", sa.Text(), nullable=False),
        sa.Column("created_at", sa.Text(), nullable=False),
        sa.Column("updated_at", sa.Text(), nullable=False),
        sa.Column("archived_at", sa.Text(), nullable=True),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_conversations_updated_at", "conversations", [sa.text("updated_at DESC")])

    op.create_table(
        "messages",
        sa.Column("internal_id", sa.Integer(), nullable=False, autoincrement=True),
        sa.Column("id", sa.Text(), nullable=False),
        sa.Column("conversation_id", sa.Text(), nullable=False),
        sa.Column("seq", sa.Integer(), nullable=False),
        sa.Column("client_id", sa.Text(), nullable=True),
        sa.Column("reply_to_id", sa.Text(), nullable=True),
        sa.Column("role", sa.Text(), nullable=False),
        sa.Column("content", sa.Text(), server_default="", nullable=False),
        sa.Column("status", sa.Text(), nullable=False),
        sa.Column("error", sa.Text(), nullable=True),
        sa.Column("provider", sa.Text(), nullable=True),
        sa.Column("model", sa.Text(), nullable=True),
        sa.Column("tokens_in", sa.Integer(), nullable=True),
        sa.Column("tokens_out", sa.Integer(), nullable=True),
        sa.Column("created_at", sa.Text(), nullable=False),
        sa.Column("updated_at", sa.Text(), nullable=False),
        sa.Column("completed_at", sa.Text(), nullable=True),
        sa.CheckConstraint("role IN ('user', 'assistant')", name="ck_messages_role"),
        sa.CheckConstraint("status IN ('streaming', 'complete', 'error', 'stopped')", name="ck_messages_status"),
        sa.CheckConstraint(
            "role = 'assistant' OR (status = 'complete' AND reply_to_id IS NULL)", name="ck_messages_user_shape"
        ),
        sa.ForeignKeyConstraint(
            ["conversation_id"], ["conversations.id"], name="fk_messages_conversation_id_conversations", ondelete="CASCADE"
        ),
        sa.ForeignKeyConstraint(
            ["reply_to_id"], ["messages.id"], name="fk_messages_reply_to_id_messages", ondelete="CASCADE"
        ),
        sa.PrimaryKeyConstraint("internal_id"),
        sa.UniqueConstraint("id"),
        sa.UniqueConstraint("conversation_id", "seq", name="uq_messages_conversation_seq"),
        sa.UniqueConstraint("conversation_id", "client_id", name="uq_messages_conversation_client"),
        sqlite_autoincrement=True,
    )
    op.create_index("ix_messages_reply_to_id", "messages", ["reply_to_id"])
    op.create_index(
        "ux_messages_one_streaming", "messages", ["conversation_id"], unique=True,
        sqlite_where=sa.text("status = 'streaming'"),
    )

    # ---- full-text search over messages.content --------------------------------
    # External-content FTS5 table keyed by the stable integer internal_id. Only rows whose status is
    # not 'streaming' are indexed, so search never shows half-written replies and streaming saves
    # do not rewrite the index. For an external-content table, removing an entry means re-supplying
    # the old values through the special 'delete' command.
    op.execute(
        """
        CREATE VIRTUAL TABLE messages_fts USING fts5(
            content,
            content='messages',
            content_rowid='internal_id',
            tokenize='unicode61 remove_diacritics 2'
        )
        """
    )
    op.execute(
        """
        CREATE TRIGGER messages_fts_ai AFTER INSERT ON messages
        WHEN new.status != 'streaming'
        BEGIN
            INSERT INTO messages_fts(rowid, content) VALUES (new.internal_id, new.content);
        END
        """
    )
    op.execute(
        """
        CREATE TRIGGER messages_fts_ad AFTER DELETE ON messages
        WHEN old.status != 'streaming'
        BEGIN
            INSERT INTO messages_fts(messages_fts, rowid, content) VALUES ('delete', old.internal_id, old.content);
        END
        """
    )
    # One trigger with two statements, so the old entry is always removed before the new one is added.
    op.execute(
        """
        CREATE TRIGGER messages_fts_au AFTER UPDATE OF content, status ON messages
        BEGIN
            INSERT INTO messages_fts(messages_fts, rowid, content)
                SELECT 'delete', old.internal_id, old.content WHERE old.status != 'streaming';
            INSERT INTO messages_fts(rowid, content)
                SELECT new.internal_id, new.content WHERE new.status != 'streaming';
        END
        """
    )

    op.create_table(
        "devices",
        sa.Column("id", sa.Text(), nullable=False),
        sa.Column("name", sa.Text(), nullable=False),
        sa.Column("token_hash", sa.Text(), nullable=False),
        sa.Column("user_agent", sa.Text(), nullable=True),
        sa.Column("created_at", sa.Text(), nullable=False),
        sa.Column("last_seen_at", sa.Text(), nullable=True),
        sa.Column("expires_at", sa.Text(), nullable=False),
        sa.Column("revoked_at", sa.Text(), nullable=True),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("token_hash"),
    )

    op.create_table(
        "pairing_codes",
        sa.Column("id", sa.Text(), nullable=False),
        sa.Column("code_hash", sa.Text(), nullable=False),
        sa.Column("created_at", sa.Text(), nullable=False),
        sa.Column("expires_at", sa.Text(), nullable=False),
        sa.Column("used_at", sa.Text(), nullable=True),
        sa.Column("device_id", sa.Text(), nullable=True),
        sa.ForeignKeyConstraint(
            ["device_id"], ["devices.id"], name="fk_pairing_codes_device_id_devices", ondelete="SET NULL"
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("code_hash"),
    )

    op.create_table(
        "memories",
        sa.Column("id", sa.Text(), nullable=False),
        sa.Column("text", sa.Text(), nullable=False),
        sa.Column("kind", sa.Text(), server_default="other", nullable=False),
        sa.Column("status", sa.Text(), server_default="candidate", nullable=False),
        sa.Column("confidence", sa.Float(), nullable=True),
        sa.Column("source_conversation_id", sa.Text(), nullable=True),
        sa.Column("source_message_id", sa.Text(), nullable=True),
        sa.Column("created_at", sa.Text(), nullable=False),
        sa.Column("updated_at", sa.Text(), nullable=False),
        sa.Column("last_confirmed_at", sa.Text(), nullable=True),
        sa.CheckConstraint("kind IN ('preference', 'fact', 'project', 'other')", name="ck_memories_kind"),
        sa.CheckConstraint("status IN ('candidate', 'active', 'rejected', 'archived')", name="ck_memories_status"),
        sa.CheckConstraint("confidence IS NULL OR (confidence >= 0 AND confidence <= 1)", name="ck_memories_confidence"),
        sa.ForeignKeyConstraint(
            ["source_conversation_id"], ["conversations.id"],
            name="fk_memories_source_conversation_id_conversations", ondelete="SET NULL",
        ),
        sa.ForeignKeyConstraint(
            ["source_message_id"], ["messages.id"], name="fk_memories_source_message_id_messages", ondelete="SET NULL"
        ),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_memories_status", "memories", ["status"])

    op.create_table(
        "events",
        sa.Column("seq", sa.Integer(), nullable=False, autoincrement=True),
        sa.Column("type", sa.Text(), nullable=False),
        sa.Column("entity_id", sa.Text(), nullable=False),
        sa.Column("conversation_id", sa.Text(), nullable=True),
        sa.Column("created_at", sa.Text(), nullable=False),
        sa.PrimaryKeyConstraint("seq"),
        sqlite_autoincrement=True,
    )
    op.create_index("ix_events_created_at", "events", ["created_at"])

    op.create_table(
        "settings",
        sa.Column("key", sa.Text(), nullable=False),
        sa.Column("value", sa.Text(), nullable=True),
        sa.PrimaryKeyConstraint("key"),
    )


def downgrade() -> None:
    op.drop_table("settings")
    op.drop_index("ix_events_created_at", table_name="events")
    op.drop_table("events")
    op.drop_index("ix_memories_status", table_name="memories")
    op.drop_table("memories")
    op.drop_table("pairing_codes")
    op.drop_table("devices")
    op.execute("DROP TRIGGER IF EXISTS messages_fts_au")
    op.execute("DROP TRIGGER IF EXISTS messages_fts_ad")
    op.execute("DROP TRIGGER IF EXISTS messages_fts_ai")
    op.execute("DROP TABLE IF EXISTS messages_fts")
    op.drop_index("ux_messages_one_streaming", table_name="messages")
    op.drop_index("ix_messages_reply_to_id", table_name="messages")
    op.drop_table("messages")
    op.drop_index("ix_conversations_updated_at", table_name="conversations")
    op.drop_table("conversations")
