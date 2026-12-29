"""Phase 4.5 database tests. The database is always built by Alembic, never create_all,
so the FTS5 table and triggers are exercised exactly as in production."""

import asyncio

import pytest
from alembic import command
from sqlalchemy import select, text
from sqlalchemy.exc import IntegrityError

from app import store
from app.database import engine as db
from app.database.migrations import alembic_config, schema_revisions
from app.database.models import Event, Memory, Message, new_id, now_iso


@pytest.fixture()
def database(tmp_path):
    db.reset_engine(str(tmp_path / "test.db"))
    command.upgrade(alembic_config(), "head")
    yield
    db.get_engine().dispose()


def finish(message_id, content="Reply text", status="complete", error=None):
    store.finalize_message(message_id, content, status, error, "groq", "m", 10, 5)


def send(conv_id, content="hello", client_id=None):
    return store.create_turn(conv_id, client_id, content)


def fts_hits(word):
    return {h["message_id"] for h in store.search_messages(word)}


def events(type_=None):
    with db.session_scope() as s:
        q = select(Event).order_by(Event.seq)
        if type_:
            q = q.where(Event.type == type_)
        return list(s.scalars(q))


# ---- migration -----------------------------------------------------------------
def test_fresh_upgrade_is_at_head_with_pragmas(database):
    current, head = schema_revisions()
    assert current == head == "0001_initial"
    with db.get_engine().connect() as c:
        assert c.exec_driver_sql("PRAGMA journal_mode").scalar() == "wal"
        assert c.exec_driver_sql("PRAGMA foreign_keys").scalar() == 1
        assert c.exec_driver_sql("PRAGMA busy_timeout").scalar() == 5000
        names = {r[0] for r in c.exec_driver_sql("SELECT name FROM sqlite_master")}
    assert {"conversations", "messages", "messages_fts", "devices", "pairing_codes", "memories", "events", "settings"} <= names
    assert {"messages_fts_ai", "messages_fts_ad", "messages_fts_au"} <= names


def test_downgrade_and_upgrade_again(database):
    command.downgrade(alembic_config(), "base")
    with db.get_engine().connect() as c:
        left = {r[0] for r in c.exec_driver_sql("SELECT name FROM sqlite_master WHERE name NOT LIKE 'sqlite_%'")}
    assert left == {"alembic_version"}
    command.upgrade(alembic_config(), "head")


# ---- search index ----------------------------------------------------------------
def test_user_message_is_indexed_but_streaming_reply_is_not(database):
    conv = store.create_conversation()
    turn = send(conv["id"], "tell me about pineapples")
    assert fts_hits("pineapples") == {turn["user"]["id"]}

    reply_id = turn["assistant"]["id"]
    store.save_partial(reply_id, "pineapples grow on plants", "groq", "m")
    assert reply_id not in fts_hits("pineapples")  # still streaming: invisible to search

    finish(reply_id, "pineapples grow on plants", "complete")
    assert fts_hits("pineapples") == {turn["user"]["id"], reply_id}


def test_update_keeps_index_in_sync(database):
    conv = store.create_conversation()
    turn = send(conv["id"])
    rid = turn["assistant"]["id"]
    finish(rid, "first version about zebras", "stopped")
    assert rid in fts_hits("zebras")
    with db.session_scope() as s:  # edit a finished message: old words leave, new words enter
        s.execute(text("UPDATE messages SET content = 'now about giraffes' WHERE id = :i"), {"i": rid})
    assert rid not in fts_hits("zebras")
    assert rid in fts_hits("giraffes")


def test_delete_and_clear_remove_search_rows(database):
    conv = store.create_conversation()
    turn = send(conv["id"], "remember the walrus")
    finish(turn["assistant"]["id"], "walrus noted")
    assert fts_hits("walrus")
    store.clear_conversation(conv["id"])
    assert not fts_hits("walrus")

    turn = send(conv["id"], "an otter appears")
    assert fts_hits("otter")
    store.delete_conversation(conv["id"])
    assert not fts_hits("otter")


def test_search_survives_vacuum_diacritics_and_odd_input(database):
    conv = store.create_conversation()
    turn = send(conv["id"], "Café résumé naïve")
    import sqlite3
    raw = sqlite3.connect(db.get_engine().url.database)  # VACUUM cannot run inside our BEGIN IMMEDIATE transactions
    raw.execute("VACUUM")
    raw.close()
    assert fts_hits("cafe") == {turn["user"]["id"]}
    assert fts_hits("resum") == {turn["user"]["id"]}  # prefix match on the last word
    assert store.search_messages('"') == []
    assert isinstance(store.search_messages("AND OR NOT ( * ^ :"), list)  # operators and punctuation never raise


# ---- constraints --------------------------------------------------------------------
def test_database_rejects_invalid_messages(database):
    conv = store.create_conversation()
    base = dict(id=new_id(), conversation_id=conv["id"], seq=1, content="x", created_at=now_iso(), updated_at=now_iso())
    bad = [
        dict(role="system", status="complete"),
        dict(role="user", status="bogus"),
        dict(role="user", status="streaming"),  # user rows must be complete
    ]
    for extra in bad:
        with pytest.raises(IntegrityError):
            with db.session_scope() as s:
                s.add(Message(**{**base, "id": new_id(), **extra}))


def test_one_streaming_reply_per_conversation(database):
    conv = store.create_conversation()
    send(conv["id"])
    with pytest.raises(store.Conflict):
        send(conv["id"], "second while first is streaming")


def test_memory_constraints(database):
    for bad in (dict(kind="nonsense"), dict(status="nonsense"), dict(confidence=1.5), dict(confidence=-0.1)):
        with pytest.raises(IntegrityError):
            with db.session_scope() as s:
                s.add(Memory(text="x", **bad))
    with db.session_scope() as s:
        s.add(Memory(text="prefers C++", kind="preference", confidence=0.8))


# ---- turns, history, idempotency ------------------------------------------------------
def test_turn_creates_pair_title_and_events(database):
    conv = store.create_conversation()
    assert conv["title"] == "New conversation"
    turn = send(conv["id"], "How do I   reverse a linked list?")
    assert (turn["user"]["seq"], turn["assistant"]["seq"]) == (1, 2)
    assert turn["assistant"]["status"] == "streaming" and turn["assistant"]["reply_to_id"] == turn["user"]["id"]
    assert store.get_conversation(conv["id"])["title"] == "How do I reverse a linked list?"
    assert [e.type for e in events()].count("message.created") == 2
    assert any(e.type == "conversation.updated" for e in events())  # title was set

    finish(turn["assistant"]["id"])
    assert events("message.updated")[-1].entity_id == turn["assistant"]["id"]
    second = send(conv["id"], "and a tree?")
    assert second["user"]["seq"] == 3
    assert store.get_conversation(conv["id"])["title"].startswith("How do I")  # title is only set once


def test_client_id_makes_send_idempotent(database):
    conv = store.create_conversation()
    first = send(conv["id"], "hello", client_id="abc")
    again = send(conv["id"], "hello", client_id="abc")
    assert first["created"] and not again["created"]
    assert again["user"]["id"] == first["user"]["id"] and again["assistant"]["id"] == first["assistant"]["id"]
    assert len(store.get_conversation(conv["id"])["messages"]) == 2


def test_history_rules(database):
    conv = store.create_conversation()
    t1 = send(conv["id"], "q1"); finish(t1["assistant"]["id"], "a1")
    t2 = send(conv["id"], "q2 failed"); finish(t2["assistant"]["id"], "partial", "error", "boom")
    t3 = send(conv["id"], "q3 stopped early"); finish(t3["assistant"]["id"], "", "stopped")
    t4 = send(conv["id"], "q4"); finish(t4["assistant"]["id"], "a4 partial", "stopped")
    t5 = send(conv["id"], "q5")
    history = [(m.role, m.content) for m in t5["history"]]
    assert history == [("user", "q1"), ("assistant", "a1"), ("user", "q4"), ("assistant", "a4 partial"), ("user", "q5")]


def test_long_assistant_replies_are_allowed_in_history(database):
    conv = store.create_conversation()
    t1 = send(conv["id"], "write a lot"); finish(t1["assistant"]["id"], "x" * 20000)
    assert len(send(conv["id"], "more")["history"][1].content) == 20000


# ---- deletes ---------------------------------------------------------------------------
def test_delete_conversation_cascades_keeps_memories_and_writes_event(database):
    conv = store.create_conversation()
    turn = send(conv["id"], "I prefer C++")
    mem_id = new_id()
    with db.session_scope() as s:
        s.add(Memory(id=mem_id, text="prefers C++", source_conversation_id=conv["id"], source_message_id=turn["user"]["id"]))
    store.delete_conversation(conv["id"])
    with db.session_scope() as s:
        assert s.scalar(select(Message.id)) is None
        mem = s.get(Memory, mem_id)
        assert mem is not None and mem.source_conversation_id is None and mem.source_message_id is None
    assert events("conversation.deleted")[-1].entity_id == conv["id"]
    with pytest.raises(store.NotFound):
        store.get_conversation(conv["id"])


def test_clear_conversation_resets_title(database):
    conv = store.create_conversation()
    t = send(conv["id"], "a topic"); finish(t["assistant"]["id"])
    cleared = store.clear_conversation(conv["id"])
    assert cleared["title"] == "New conversation"
    assert store.get_conversation(conv["id"])["messages"] == []
    assert send(conv["id"], "fresh start")["user"]["seq"] == 1


def test_rename_and_archive(database):
    conv = store.create_conversation()
    store.update_conversation(conv["id"], title="  My chat  ")
    assert store.get_conversation(conv["id"])["title"] == "My chat"
    store.update_conversation(conv["id"], archived=True)
    assert store.list_conversations() == []
    assert len(store.list_conversations(include_archived=True)) == 1
    store.update_conversation(conv["id"], archived=False)
    assert len(store.list_conversations()) == 1


# ---- startup recovery and event pruning --------------------------------------------------
def test_recover_interrupted_keeps_partial_text(database):
    conv = store.create_conversation()
    turn = send(conv["id"])
    store.save_partial(turn["assistant"]["id"], "half a sent", "groq", "m")
    assert store.recover_interrupted() == 1
    m = store.get_message(turn["assistant"]["id"])
    assert (m["status"], m["error"], m["content"]) == ("error", "Interrupted by a restart", "half a sent")
    assert store.recover_interrupted() == 0
    assert send(conv["id"], "works again")["created"]  # no longer blocked by a streaming row


def test_event_pruning(database, monkeypatch):
    from app import config
    store.create_conversation()
    with db.session_scope() as s:
        s.execute(text("UPDATE events SET created_at = '2020-01-01T00:00:00.000Z'"))
    monkeypatch.setattr(config, "EVENT_RETENTION_DAYS", 0)
    assert store.prune_old_events() == 0 and len(events()) == 1  # default: keep forever
    monkeypatch.setattr(config, "EVENT_RETENTION_DAYS", 30)
    assert store.prune_old_events() == 1 and events() == []


# ---- generation task ---------------------------------------------------------------------
def test_generation_completes_and_records_metadata(database, monkeypatch):
    from app import generation

    async def fake_llm(messages, mode="auto", result=None):
        result.provider, result.model = "groq", "fake-model"
        for tok in ("Hello", " there", "!"):
            yield tok
        result.tokens_in, result.tokens_out = 7, 3

    monkeypatch.setattr(generation, "llm_stream", fake_llm)
    conv = store.create_conversation()
    turn = send(conv["id"], "hi")

    async def scenario():
        gen = generation.start(turn["assistant"]["id"], conv["id"], turn["history"], "auto")
        seen = [item async for item in gen.subscribe()]  # a late subscriber still gets everything
        await gen.done.wait()
        return seen

    seen = asyncio.run(scenario())
    assert seen[0][0] == "snapshot" and seen[-1] == ("end", "complete", None)
    assert "".join(i[1] for i in seen if i[0] in ("snapshot", "token")) == "Hello there!"
    m = store.get_message(turn["assistant"]["id"])
    assert (m["status"], m["content"], m["provider"], m["model"], m["tokens_in"], m["tokens_out"]) == (
        "complete", "Hello there!", "groq", "fake-model", 7, 3)
    assert m["completed_at"] is not None
    assert turn["assistant"]["id"] in fts_hits("there")
    assert generation.get(turn["assistant"]["id"]) is None


def test_generation_failure_keeps_partial_and_stop_works(database, monkeypatch):
    from app import generation
    from app.errors import LLMError

    async def failing(messages, mode="auto", result=None):
        yield "partial "
        raise LLMError("The reply was cut off. Please try again.")

    async def endless(messages, mode="auto", result=None):
        yield "one "
        while True:
            await asyncio.sleep(0.05)
            yield "more "

    conv = store.create_conversation()

    monkeypatch.setattr(generation, "llm_stream", failing)
    t1 = send(conv["id"], "will fail")

    async def run_failing():
        gen = generation.start(t1["assistant"]["id"], conv["id"], t1["history"], "auto")
        await gen.done.wait()

    asyncio.run(run_failing())
    m = store.get_message(t1["assistant"]["id"])
    assert (m["status"], m["content"], m["error"]) == ("error", "partial ", "The reply was cut off. Please try again.")

    monkeypatch.setattr(generation, "llm_stream", endless)
    t2 = send(conv["id"], "will be stopped")

    async def run_stop():
        generation.start(t2["assistant"]["id"], conv["id"], t2["history"], "auto")
        await asyncio.sleep(0.3)
        assert await generation.stop(t2["assistant"]["id"]) is True
        assert await generation.stop(t2["assistant"]["id"]) is False  # already finished

    asyncio.run(run_stop())
    m = store.get_message(t2["assistant"]["id"])
    assert m["status"] == "stopped" and m["content"].startswith("one more") and m["error"] is None
