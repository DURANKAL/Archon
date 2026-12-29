"""SQLite engine and sessions.

Every connection gets the same settings (WAL, foreign keys ON, busy timeout, synchronous=NORMAL).
Every transaction starts with BEGIN IMMEDIATE, so a transaction that reads and then writes
(for example, working out the next message number) can never fail with a stale snapshot:
it waits for its turn instead. Transactions are short, so the wait is a few milliseconds.

Sessions are never shared between threads or tasks. Each operation opens its own short session
with session_scope().
"""

import logging
import os
from collections.abc import Iterator
from contextlib import contextmanager

from sqlalchemy import Engine, create_engine, event
from sqlalchemy.engine import URL
from sqlalchemy.orm import Session

from app import config

log = logging.getLogger("archon.db")

_engine: Engine | None = None


def _make_engine(path: str) -> Engine:
    os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
    engine = create_engine(
        URL.create("sqlite", database=path),
        connect_args={"check_same_thread": False},
    )

    @event.listens_for(engine, "connect")
    def _on_connect(dbapi_conn, _record):
        # Take over transaction control from the sqlite3 module so BEGIN IMMEDIATE below is honoured.
        dbapi_conn.isolation_level = None
        cur = dbapi_conn.cursor()
        cur.execute("PRAGMA journal_mode=WAL")
        cur.execute("PRAGMA foreign_keys=ON")
        cur.execute(f"PRAGMA busy_timeout={int(config.SQLITE_BUSY_TIMEOUT_MS)}")
        cur.execute("PRAGMA synchronous=NORMAL")
        cur.close()

    @event.listens_for(engine, "begin")
    def _on_begin(conn):
        conn.exec_driver_sql("BEGIN IMMEDIATE")

    return engine


def get_engine() -> Engine:
    global _engine
    if _engine is None:
        _engine = _make_engine(config.DATABASE_PATH)
        log.info("database: %s", config.DATABASE_PATH)
    return _engine


def reset_engine(path: str | None = None) -> Engine:
    """Close the current engine and open a new one (used by tests and tools)."""
    global _engine
    if _engine is not None:
        _engine.dispose()
    _engine = _make_engine(path or config.DATABASE_PATH)
    return _engine


def new_session() -> Session:
    return Session(get_engine(), expire_on_commit=False)


@contextmanager
def session_scope() -> Iterator[Session]:
    """One short transaction: commit on success, roll back on any error."""
    session = new_session()
    try:
        yield session
        session.commit()
    except BaseException:
        session.rollback()
        raise
    finally:
        session.close()
