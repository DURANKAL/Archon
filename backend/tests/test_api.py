"""HTTP-level tests of the conversation endpoints, with a fake model so no provider is called."""

import asyncio
import json
import time

import pytest
from alembic import command
from fastapi.testclient import TestClient

from app import config, generation
from app.database import engine as db
from app.database.migrations import alembic_config


@pytest.fixture()
def client(tmp_path, monkeypatch):
    db.reset_engine(str(tmp_path / "api.db"))
    command.upgrade(alembic_config(), "head")

    async def fake_llm(messages, mode="auto", result=None):
        result.provider, result.model = "groq", "fake-model"
        for tok in ("Hi", " from", " Archon"):
            await asyncio.sleep(0.05)
            yield tok
        result.tokens_in, result.tokens_out = 4, 3

    monkeypatch.setattr(generation, "llm_stream", fake_llm)
    monkeypatch.setattr(config, "AUTH_REQUIRED", False)  # these tests are about conversations; test_auth.py covers sign-in
    from app.main import app
    with TestClient(app) as c:
        yield c
    db.get_engine().dispose()


def sse_events(response):
    out = []
    for line in response.iter_lines():
        if line.startswith("data: "):
            body = line[6:]
            out.append(body if body == "[DONE]" else json.loads(body))
    return out


def wait_until_done(client, message_id, timeout=5.0):
    end = time.time() + timeout
    while time.time() < end:
        m = client.get(f"/api/messages/{message_id}").json()
        if m["status"] != "streaming":
            return m
        time.sleep(0.05)
    raise AssertionError("reply never finished")


def test_health_and_ready(client):
    assert client.get("/api/health").json() == {"status": "ok"}
    r = client.get("/api/ready")
    assert r.status_code == 200 and r.json()["status"] == "ready"


def test_full_conversation_flow(client):
    conv = client.post("/api/conversations").json()
    assert conv["title"] == "New conversation"

    sent = client.post(f"/api/conversations/{conv['id']}/messages", json={"client_id": "c1", "content": "Hello Archon"})
    assert sent.status_code == 202
    body = sent.json()
    reply_id = body["assistant_message"]["id"]

    with client.stream("GET", f"/api/messages/{reply_id}/stream") as r:
        events = sse_events(r)
    assert events[-1] == "[DONE]"
    assert "".join(e.get("token", "") + e.get("snapshot", "") for e in events if isinstance(e, dict)) == "Hi from Archon"

    done = wait_until_done(client, reply_id)
    assert (done["status"], done["content"], done["provider"], done["model"]) == ("complete", "Hi from Archon", "groq", "fake-model")

    # attaching again after it finished returns the stored text
    with client.stream("GET", f"/api/messages/{reply_id}/stream") as r:
        again = sse_events(r)
    assert again[0] == {"snapshot": "Hi from Archon", "status": "complete"} and again[-1] == "[DONE]"

    # retrying the same send does not duplicate anything
    retry = client.post(f"/api/conversations/{conv['id']}/messages", json={"client_id": "c1", "content": "Hello Archon"}).json()
    assert retry["created"] is False and retry["assistant_message"]["id"] == reply_id

    full = client.get(f"/api/conversations/{conv['id']}").json()
    assert full["title"] == "Hello Archon" and [m["role"] for m in full["messages"]] == ["user", "assistant"]
    assert client.get("/api/search", params={"q": "archon"}).json()[0]["conversation_id"] == conv["id"]
    assert [c["id"] for c in client.get("/api/conversations").json()] == [conv["id"]]


def test_second_send_while_streaming_is_409_and_stop_keeps_partial(client):
    conv = client.post("/api/conversations").json()
    first = client.post(f"/api/conversations/{conv['id']}/messages", json={"content": "one"}).json()
    clash = client.post(f"/api/conversations/{conv['id']}/messages", json={"content": "two"})
    assert clash.status_code == 409

    time.sleep(0.08)
    stopped = client.post(f"/api/messages/{first['assistant_message']['id']}/stop").json()
    assert stopped["status"] == "stopped"
    ok = client.post(f"/api/conversations/{conv['id']}/messages", json={"content": "two"})
    assert ok.status_code == 202


def test_validation_and_not_found(client):
    conv = client.post("/api/conversations").json()
    assert client.post(f"/api/conversations/{conv['id']}/messages", json={"content": ""}).status_code == 422
    assert client.post(f"/api/conversations/{conv['id']}/messages", json={"content": "   "}).status_code == 422
    assert client.post("/api/conversations/nope/messages", json={"content": "hi"}).status_code == 404
    assert client.get("/api/messages/nope/stream").status_code == 404
    assert client.get("/api/conversations/nope").status_code == 404


def test_delete_while_streaming_stops_it_first(client):
    conv = client.post("/api/conversations").json()
    client.post(f"/api/conversations/{conv['id']}/messages", json={"content": "hello"})
    assert client.delete(f"/api/conversations/{conv['id']}").status_code == 204
    assert client.get(f"/api/conversations/{conv['id']}").status_code == 404
    assert client.get("/api/search", params={"q": "hello"}).json() == []


def test_rename_clear(client):
    conv = client.post("/api/conversations", json={"title": "Plans"}).json()
    assert client.patch(f"/api/conversations/{conv['id']}", json={"title": "Better"}).json()["title"] == "Better"
    sent = client.post(f"/api/conversations/{conv['id']}/messages", json={"content": "hi"}).json()
    wait_until_done(client, sent["assistant_message"]["id"])
    cleared = client.post(f"/api/conversations/{conv['id']}/clear").json()
    assert cleared["title"] == "New conversation"
    assert client.get(f"/api/conversations/{conv['id']}").json()["messages"] == []
