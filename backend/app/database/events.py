"""The change log. Call add_event() inside the same transaction as the change it describes."""

from datetime import datetime, timedelta, timezone

from sqlalchemy import delete
from sqlalchemy.orm import Session

from app.database.models import Event, now_iso


def add_event(session: Session, type_: str, entity_id: str, conversation_id: str | None = None) -> None:
    session.add(Event(type=type_, entity_id=entity_id, conversation_id=conversation_id, created_at=now_iso()))


def prune_events(session: Session, retention_days: int) -> int:
    """Delete events older than retention_days. 0 (the default) keeps everything."""
    if retention_days <= 0:
        return 0
    cutoff = (datetime.now(timezone.utc) - timedelta(days=retention_days)).strftime("%Y-%m-%dT%H:%M:%S.%f")[:-3] + "Z"
    return session.execute(delete(Event).where(Event.created_at < cutoff)).rowcount or 0
