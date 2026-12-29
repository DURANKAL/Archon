"""Pairing, device sessions, revocation, rate limiting, the Origin check and the CLI."""

import hashlib

import pytest
from alembic import command
from fastapi.testclient import TestClient
from sqlalchemy import select, text

from app import auth, cli, config
from app.database import engine as db
from app.database.migrations import alembic_config
from app.database.models import Device, Event, PairingCode


@pytest.fixture()
def client(tmp_path, monkeypatch):
    db.reset_engine(str(tmp_path / "auth.db"))
    command.upgrade(alembic_config(), "head")
    monkeypatch.setattr(config, "AUTH_REQUIRED", True)
    monkeypatch.setattr(config, "COOKIE_SECURE", False)  # the test client talks plain HTTP
    auth.pairing_limiter.reset()
    from app.main import app
    with TestClient(app) as c:
        c.app_instance = app
        yield c
    db.get_engine().dispose()


def other_device(client):
    """A second browser: same app, separate cookie jar."""
    return TestClient(client.app_instance)


def pair(c, name="Pixel 8", code=None):
    code = code or auth.create_pairing_code()["code"]
    return c.post("/api/auth/pair", json={"code": code, "name": name})


def devices_in_db():
    with db.session_scope() as s:
        return list(s.scalars(select(Device)))


# ---- protection ----------------------------------------------------------------------
def test_everything_but_health_and_pairing_needs_a_device(client):
    assert client.get("/api/health").status_code == 200
    assert client.get("/api/ready").status_code == 200
    assert client.get("/api/conversations").status_code == 401
    assert client.post("/api/conversations").status_code == 401
    assert client.get("/api/usage").status_code == 401
    assert client.post("/api/chat", json={"messages": [{"role": "user", "content": "hi"}]}).status_code == 401
    assert client.post("/api/conversations/x/messages", json={"content": "hi"}).status_code == 401
    assert client.get("/api/messages/x/stream").status_code == 401
    assert client.get("/api/search", params={"q": "hi"}).status_code == 401
    assert client.get("/api/auth/me").status_code == 401
    assert client.get("/api/devices").status_code == 401


def test_pairing_gives_access(client):
    r = pair(client, "Pixel 8")
    assert r.status_code == 200 and r.json()["name"] == "Pixel 8" and "token_hash" not in r.json()
    assert client.get("/api/conversations").status_code == 200
    me = client.get("/api/auth/me").json()
    assert me["auth_required"] is True and me["device"]["name"] == "Pixel 8"


def test_auth_can_be_switched_off_for_development(client, monkeypatch):
    monkeypatch.setattr(config, "AUTH_REQUIRED", False)
    assert client.get("/api/conversations").status_code == 200
    assert client.get("/api/auth/me").json() == {"auth_required": False, "device": None}


# ---- what is stored ----------------------------------------------------------------------
def test_only_hashes_are_stored(client):
    made = auth.create_pairing_code()
    pair(client, code=made["code"])
    token = client.cookies.get(config.COOKIE_NAME)
    assert len(token) >= 43  # 32 random bytes, url-safe base64
    (device,) = devices_in_db()
    assert device.token_hash == hashlib.sha256(token.encode()).hexdigest()
    with db.session_scope() as s:
        raw = s.execute(text("SELECT * FROM devices")).fetchall() + s.execute(text("SELECT * FROM pairing_codes")).fetchall()
        assert token not in str(raw)
        assert made["code"].replace("-", "") not in str(raw)
        pc = s.scalar(select(PairingCode))
        assert pc.code_hash == hashlib.sha256(made["code"].replace("-", "").encode()).hexdigest() and pc.device_id == device.id


def test_cookie_flags(client, monkeypatch):
    monkeypatch.setattr(config, "COOKIE_SECURE", True)
    header = pair(client).headers["set-cookie"].lower()
    assert "httponly" in header and "samesite=strict" in header and "secure" in header and "path=/" in header
    monkeypatch.setattr(config, "COOKIE_SECURE", False)
    assert "secure" not in pair(other_device(client)).headers["set-cookie"].lower()


def test_pairing_code_shape(client):
    made = auth.create_pairing_code()
    code = made["code"]
    assert len(code) == 9 and code[4] == "-" and set(code.replace("-", "")) <= set(auth.CODE_ALPHABET)
    assert pair(client, code=code.lower().replace("-", " ")).status_code == 200  # typing style does not matter


# ---- pairing failures ---------------------------------------------------------------------
def test_code_is_single_use(client):
    code = auth.create_pairing_code()["code"]
    assert pair(client, code=code).status_code == 200
    assert pair(other_device(client), code=code).status_code == 401


def test_expired_and_wrong_codes_look_the_same(client):
    code = auth.create_pairing_code()["code"]
    with db.session_scope() as s:
        s.execute(text("UPDATE pairing_codes SET expires_at = '2020-01-01T00:00:00.000Z'"))
    expired = pair(client, code=code)
    wrong = pair(client, code="ABCD-EFGH")
    short = pair(client, code="12")
    assert expired.status_code == wrong.status_code == short.status_code == 401
    assert expired.json() == wrong.json() == short.json()
    assert devices_in_db() == []


def test_failed_attempts_are_limited_in_total(client):
    good = auth.create_pairing_code()["code"]
    for i in range(config.PAIRING_MAX_FAILURES_PER_MINUTE):
        assert pair(client, code=f"WRONG-{i:03d}").status_code == 401
    blocked = pair(client, code=good)  # even the right code waits
    assert blocked.status_code == 429 and int(blocked.headers["retry-after"]) >= 1
    assert devices_in_db() == []
    auth.pairing_limiter.reset()  # stands in for "a minute later"
    assert pair(client, code=good).status_code == 200


# ---- sessions ----------------------------------------------------------------------------
def test_session_slides_but_writes_at_most_once_a_minute(client):
    pair(client)
    with db.session_scope() as s:
        s.execute(text("UPDATE devices SET last_seen_at = '2020-01-01T00:00:00.000Z', expires_at = '2099-01-01T00:00:00.000Z'"))
        s.execute(text("UPDATE devices SET expires_at = strftime('%Y-%m-%dT%H:%M:%fZ', 'now', '+1 day')"))
    soon = devices_in_db()[0].expires_at
    client.get("/api/auth/me")
    (d,) = devices_in_db()
    assert d.expires_at > soon and d.last_seen_at > "2021"  # pushed about 30 days ahead
    seen = d.last_seen_at
    client.get("/api/auth/me")
    assert devices_in_db()[0].last_seen_at == seen  # within the minute: no write


def test_expired_session_is_rejected(client):
    pair(client)
    with db.session_scope() as s:
        s.execute(text("UPDATE devices SET expires_at = '2020-01-01T00:00:00.000Z'"))
    assert client.get("/api/conversations").status_code == 401


def test_garbage_cookie_is_rejected(client):
    client.cookies.set(config.COOKIE_NAME, "not-a-real-token")
    assert client.get("/api/conversations").status_code == 401


# ---- devices, revoking, logout ---------------------------------------------------------------
def test_revoking_signs_that_device_out_and_writes_an_event(client):
    pair(client, "Laptop")
    phone = other_device(client)
    pair(phone, "Phone")
    listed = client.get("/api/devices").json()
    assert {d["name"] for d in listed} == {"Laptop", "Phone"}
    assert [d["name"] for d in listed if d["current"]] == ["Laptop"]
    assert all("token_hash" not in d for d in listed)

    phone_id = next(d["id"] for d in listed if d["name"] == "Phone")
    assert phone.get("/api/conversations").status_code == 200
    assert client.delete(f"/api/devices/{phone_id}").status_code == 204
    assert phone.get("/api/conversations").status_code == 401           # next request is refused
    assert client.get("/api/conversations").status_code == 200           # others are unaffected
    assert client.delete(f"/api/devices/{phone_id}").status_code == 204  # repeating is safe
    assert client.delete("/api/devices/nope").status_code == 404
    with db.session_scope() as s:
        events = list(s.scalars(select(Event).where(Event.type == "device.revoked")))
    assert [e.entity_id for e in events] == [phone_id]  # written once, not twice
    assert [d["name"] for d in client.get("/api/devices").json()] == ["Laptop"]


def test_logout_revokes_this_device_only(client):
    pair(client, "Laptop")
    phone = other_device(client)
    pair(phone, "Phone")
    assert client.post("/api/auth/logout").status_code == 204
    assert client.get("/api/conversations").status_code == 401
    assert phone.get("/api/conversations").status_code == 200


def test_a_paired_device_can_make_a_code_for_another(client):
    pair(client)
    code = client.post("/api/auth/pairing-codes").json()["code"]
    tablet = other_device(client)
    assert pair(tablet, "Tablet", code=code).status_code == 200
    assert tablet.get("/api/conversations").status_code == 200
    assert other_device(client).post("/api/auth/pairing-codes").status_code == 401  # needs sign-in


# ---- origin check -----------------------------------------------------------------------------
def test_origin_check_on_state_changing_requests(client):
    pair(client)
    evil = {"Origin": "https://evil.example"}
    assert client.post("/api/conversations", headers=evil).status_code == 403
    assert client.delete("/api/devices/nope", headers=evil).status_code == 403
    assert client.get("/api/conversations", headers=evil).status_code == 200            # reads are not state-changing
    assert client.post("/api/conversations", headers={"Origin": "http://testserver"}).status_code == 201  # own origin
    assert client.post("/api/conversations", headers={"Origin": "null"}).status_code == 403
    assert client.post("/api/conversations").status_code == 201                          # no Origin: curl and scripts
    assert client.post("/api/auth/pair", json={"code": "x", "name": "n"}, headers=evil).status_code == 403


def test_configured_origins_are_allowed(client, monkeypatch):
    pair(client)
    monkeypatch.setattr(config, "FRONTEND_ORIGINS", ["http://localhost:5173"])
    assert client.post("/api/conversations", headers={"Origin": "http://localhost:5173"}).status_code == 201
    monkeypatch.setattr(config, "EXTRA_ALLOWED_ORIGINS", ["https://pc.tailnet.ts.net"])
    assert client.post("/api/conversations", headers={"Origin": "https://pc.tailnet.ts.net"}).status_code == 201
    forwarded = {"Origin": "https://pc.tailnet.ts.net", "X-Forwarded-Host": "pc.tailnet.ts.net"}
    monkeypatch.setattr(config, "EXTRA_ALLOWED_ORIGINS", [])
    assert client.post("/api/conversations", headers=forwarded).status_code == 201     # behind tailscale serve


# ---- command line ----------------------------------------------------------------------------
def test_cli_pair_devices_revoke(client, capsys):
    assert cli.main(["pair"]) == 0
    out = capsys.readouterr().out
    code = next(w for w in out.split() if len(w) == 9 and w[4] == "-")
    assert pair(client, "Cli phone", code=code).status_code == 200

    assert cli.main(["devices"]) == 0
    listing = capsys.readouterr().out
    assert "Cli phone" in listing
    device_id = listing.split()[0]
    assert cli.main(["revoke", device_id]) == 0
    assert client.get("/api/conversations").status_code == 401
    assert cli.main(["revoke", "nope"]) == 1
    capsys.readouterr()
    assert cli.main(["devices"]) == 0 and "No paired devices" in capsys.readouterr().out


def test_cli_refuses_an_unmigrated_database(tmp_path, capsys):
    db.reset_engine(str(tmp_path / "empty.db"))
    assert cli.main(["pair"]) == 1
    assert "alembic upgrade head" in capsys.readouterr().out
