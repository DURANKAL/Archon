"""Alembic environment. Uses the same engine (and SQLite settings) as the app."""

from alembic import context

from app.database.engine import get_engine
from app.database.models import Base

config = context.config
target_metadata = Base.metadata


def include_object(obj, name, type_, reflected, compare_to):
    # The FTS5 index and its shadow tables are created by hand in 0001_initial.
    if type_ == "table" and name.startswith("messages_fts"):
        return False
    # Alembic cannot compare expression indexes (updated_at DESC) and would report a false change every time.
    if type_ == "index" and name == "ix_conversations_updated_at":
        return False
    return True


def run_migrations_online() -> None:
    with get_engine().connect() as connection:
        context.configure(
            connection=connection,
            target_metadata=target_metadata,
            include_object=include_object,
            render_as_batch=True,  # SQLite cannot ALTER most things in place
        )
        with context.begin_transaction():
            context.run_migrations()


if context.is_offline_mode():
    raise RuntimeError("Offline (--sql) migrations are not supported; run 'alembic upgrade head'.")
run_migrations_online()
