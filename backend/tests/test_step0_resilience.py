"""Phase 4.7, Step 0: does ARCHON really keep working when clients and servers misbehave?

Unlike test_api.py (which uses the in-process TestClient), these tests start a REAL uvicorn server on a
real port and talk to it over real HTTP with httpx, so a dropped connection is a genuine dropped
connection. The language model is replaced by a slow fake: 20 tokens, 0.1 s apart (about 2 seconds).

All app imports happen inside fixtures on purpose: conftest.py's `archon` fixture wipes `app.*` from
sys.modules, and module-level imports here would then point at stale copies.
"""

import asyncio
import socket
import threading
import time
from types import SimpleNamespace

import httpx
import pytest
import uvicorn
from alembic import command

TOKENS = [f"t{i} " for i in range(20)]
FULL = "".join(TOKENS)


def _free_port() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


class Live:
    """A real uvicorn server that can be stopped and started again on the same database."""

    def __init__(self, app, port):
        self.app, self.port = app, port
        self.base = f"http://127.0.0.1:{port}"
        self.server = None
        self.thread = None

    def start(self):
        self.server = uvicorn.Server(uvicorn.Config(self.app, port=self.port, log_level="error"))
        self.thread = threading.Thread(target=self.server.run, daemon=True)
        self.thread.start()
        end = time.time() + 10
        while not self.server.started:
            assert time.time() < end, "server did not start"
            time.sleep(0.05)

    def stop(self):
        """A graceful stop: this runs the app's shutdown code, like Ctrl+C or `docker stop`."""
        self.server.should_exit = True
        self.thread.join(15)
        assert not self.thread.is_alive(), "server did not stop"


@pytest.fixture()
def live(tmp_path, monkeypatch):
    from app import config, generation
    from app.database import engine as db
    from app.database.migrations import alembic_config

    db.reset_engine(str(tmp_path / "step0.db"))
    command.upgrade(alembic_config(), "head")
    monkeypatch.setattr(config, "AUTH_REQUIRED", False)

    async def slow_llm(messages, mode="auto", result=None):
        result.provider, result.model = "fake", "fake-model"
        for t in TOKENS:
            await asyncio.sleep(0.1)
            yield t
        result.tokens_in, result.tokens_out = 1, 1

    monkeypatch.setattr(generation, "llm_stream", slow_llm)
    from app.main import app

    srv = Live(app, _free_port())
    srv.start()
    srv.config, srv.db = config, db
    yield srv
    if srv.thread.is_alive():
        srv.stop()
    db.get_engine().dispose()


# ---- helpers -------------------------------------------------------------------------
def new_chat(base, client=httpx):
    conv = client.post(f"{base}/api/conversations").json()
    sent = client.post(f"{base}/api/conversations/{conv['id']}/messages", json={"content": "hello"})
    assert sent.status_code == 202, sent.text
    return conv["id"], sent.json()["assistant_message"]["id"]


def read_stream(base, mid, stop_after_tokens=None, client=httpx):
    """Attach to a reply. Returns (first_snapshot, live_tokens_text, finished_cleanly). The text seen is
    first_snapshot + live_tokens_text.
    With stop_after_tokens, hang up once that many live tokens have arrived (a phone losing signal)."""
    import json

    snapshot, tokens, clean = None, [], False
    with client.stream("GET", f"{base}/api/messages/{mid}/stream", timeout=15) as r:
        assert r.status_code == 200, r.status_code
        for line in r.iter_lines():
            if not line.startswith("data:"):
                continue
            payload = line[5:].strip()
            if payload == "[DONE]":
                clean = True
                break
            ev = json.loads(payload)
            if "snapshot" in ev and snapshot is None:
                snapshot = ev["snapshot"]
            if "token" in ev:
                tokens.append(ev["token"])
                if stop_after_tokens and len(tokens) >= stop_after_tokens:
                    break  # leaving the with-block closes the connection
    return snapshot, "".join(tokens), clean


def wait_done(base, mid, timeout=10.0, client=httpx):
    end = time.time() + timeout
    while time.time() < end:
        m = client.get(f"{base}/api/messages/{mid}").json()
        if m["status"] != "streaming":
            return m
        time.sleep(0.1)
    raise AssertionError("reply never finished")


# ---- 1. closing the browser does not stop the reply ------------------------------------------
def test_reply_finishes_after_the_client_disconnects(live):
    _, mid = new_chat(live.base)
    _, partial, clean = read_stream(live.base, mid, stop_after_tokens=3)
    assert not clean and 0 < len(partial) < len(FULL)  # we really did hang up early
    final = wait_done(live.base, mid)
    assert final["status"] == "complete" and final["content"] == FULL
    assert final["provider"] == "fake" and final["error"] is None


def test_reply_finishes_when_nobody_ever_attaches(live):
    _, mid = new_chat(live.base)  # send, then never open the stream at all
    final = wait_done(live.base, mid)
    assert final["status"] == "complete" and final["content"] == FULL


# ---- 2. reconnecting catches up ---------------------------------------------------------------
def test_reconnect_gets_text_so_far_then_the_rest_with_nothing_lost_or_doubled(live):
    _, mid = new_chat(live.base)
    time.sleep(0.5)  # the reply is already under way when the first device attaches (as on a slower machine)
    snap1, live1, _ = read_stream(live.base, mid, stop_after_tokens=4)
    seen_before_drop = (snap1 or "") + live1  # a stream starts with a snapshot, then live tokens
    assert snap1, "first attach should start with the text so far"
    snapshot, rest, clean = read_stream(live.base, mid)  # attach again
    assert clean
    assert snapshot and FULL.startswith(snapshot)  # the text so far, from the start
    assert snapshot.startswith(seen_before_drop)  # includes everything seen before the drop
    assert snapshot + rest == FULL  # exact: no gap, no repeat


def test_two_devices_follow_the_same_reply_at_once(live):
    _, mid = new_chat(live.base)
    results = {}

    def follow(name):
        snap, text, clean = read_stream(live.base, mid)
        results[name] = (snap or "") + text, clean

    threads = [threading.Thread(target=follow, args=(n,)) for n in ("laptop", "phone")]
    for t in threads:
        t.start()
    for t in threads:
        t.join(15)
    assert results == {"laptop": (FULL, True), "phone": (FULL, True)}


def test_attaching_after_completion_returns_the_stored_reply(live):
    _, mid = new_chat(live.base)
    wait_done(live.base, mid)
    snapshot, rest, clean = read_stream(live.base, mid)
    assert (snapshot, rest, clean) == (FULL, "", True)


# ---- 3. server restarts ------------------------------------------------------------------------
def test_graceful_restart_keeps_partial_text_marks_it_interrupted_and_chat_works_again(live):
    cid, mid = new_chat(live.base)
    time.sleep(0.6)  # let a few tokens be produced and saved
    live.stop()  # Ctrl+C / docker stop in the middle of a reply

    from app import store
    m = store.get_message(mid)
    assert m["status"] == "error" and m["error"] == "Interrupted by a restart"
    assert m["content"] and FULL.startswith(m["content"]) and m["content"] != FULL  # partial text kept

    live.start()
    assert httpx.get(f"{live.base}/api/ready").status_code == 200
    again = httpx.post(f"{live.base}/api/conversations/{cid}/messages", json={"content": "second try"})
    assert again.status_code == 202  # the conversation is not stuck behind the interrupted reply
    assert wait_done(live.base, again.json()["assistant_message"]["id"])["status"] == "complete"
    assert store.get_message(mid)["status"] == "error"  # and the old one stays as it was


def test_crash_leaves_a_streaming_row_and_startup_repairs_it(live):
    """Simulates kill -9 / power cut: a reply is left marked 'streaming' with no process behind it."""
    from app import store

    live.stop()
    conv = store.create_conversation()
    turn = store.create_turn(conv["id"], None, "was in the middle of this")
    store.save_partial(turn["assistant"]["id"], "half a sentence", "fake", "fake-model")
    assert store.get_message(turn["assistant"]["id"])["status"] == "streaming"

    live.start()  # startup must repair it
    m = store.get_message(turn["assistant"]["id"])
    assert (m["status"], m["content"]) == ("error", "half a sentence")
    ok = httpx.post(f"{live.base}/api/conversations/{conv['id']}/messages", json={"content": "carry on"})
    assert ok.status_code == 202


def test_data_survives_a_restart(live):
    cid, mid = new_chat(live.base)
    wait_done(live.base, mid)
    live.stop()
    live.start()
    conv = httpx.get(f"{live.base}/api/conversations/{cid}").json()
    assert [m["role"] for m in conv["messages"]] == ["user", "assistant"]
    assert conv["messages"][1]["content"] == FULL
    assert httpx.get(f"{live.base}/api/search", params={"q": "hello"}).json()  # the search index survived too


# ---- 4. the same behaviour with sign-in switched on --------------------------------------------
@pytest.fixture()
def signed_in(live):
    """A client holding a real session cookie, obtained over real HTTP."""
    from app import auth

    live.config.AUTH_REQUIRED = True
    live.config.COOKIE_SECURE = False  # plain http on localhost
    auth.pairing_limiter.reset()
    client = httpx.Client(base_url=live.base, timeout=15)
    code = auth.create_pairing_code()["code"]
    r = client.post("/api/auth/pair", json={"code": code, "name": "step0 laptop"})
    assert r.status_code == 200 and client.cookies.get(live.config.COOKIE_NAME)
    live.client = client
    yield live
    client.close()


def test_signed_in_reply_survives_disconnect_and_reattach(signed_in):
    base, c = signed_in.base, signed_in.client
    _, mid = new_chat("", client=c)
    read_stream("", mid, stop_after_tokens=3, client=c)
    snapshot, rest, clean = read_stream("", mid, client=c)
    assert clean and snapshot + rest == FULL
    assert httpx.get(f"{base}/api/messages/{mid}/stream").status_code == 401  # no cookie, no stream


def test_revoked_device_cannot_reattach_but_the_reply_still_finishes(signed_in):
    base, c = signed_in.base, signed_in.client
    _, mid = new_chat("", client=c)
    me = c.get("/api/auth/me").json()["device"]
    assert c.delete(f"/api/devices/{me['id']}").status_code == 204
    assert c.get(f"/api/messages/{mid}/stream").status_code == 401
    assert c.get(f"/api/messages/{mid}").status_code == 401
    from app import store
    end = time.time() + 10
    while store.get_message(mid)["status"] == "streaming" and time.time() < end:
        time.sleep(0.1)
    assert store.get_message(mid)["status"] == "complete"  # revoking never corrupts the work in flight