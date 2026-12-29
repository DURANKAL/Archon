"""Startup checks: SQLite has FTS5, and the database is migrated to the latest revision."""

import sqlite3
from pathlib import Path

from alembic.config import Config
from alembic.runtime.migration import MigrationContext
from alembic.script import ScriptDirectory

from app.database.engine import get_engine

BACKEND_DIR = Path(__file__).resolve().parents[2]


def alembic_config() -> Config:
    cfg = Config(str(BACKEND_DIR / "alembic.ini"))
    cfg.set_main_option("script_location", str(BACKEND_DIR / "alembic"))
    return cfg


def check_fts5() -> None:
    conn = sqlite3.connect(":memory:")
    try:
        conn.execute("CREATE VIRTUAL TABLE t USING fts5(x)")
    except sqlite3.OperationalError as exc:
        raise RuntimeError("This Python's SQLite was built without FTS5, which Archon needs for search.") from exc
    finally:
        conn.close()


def schema_revisions() -> tuple[str | None, str | None]:
    """Return (current revision in the database, latest revision in the code)."""
    with get_engine().connect() as conn:
        current = MigrationContext.configure(conn).get_current_revision()
    head = ScriptDirectory.from_config(alembic_config()).get_current_head()
    return current, head


def assert_schema_current() -> None:
    current, head = schema_revisions()
    if current != head:
        raise RuntimeError(
            f"The database is at revision {current or 'none'} but the code expects {head}. "
            "Run this from the backend folder, then start Archon again:  alembic upgrade head"
        )
