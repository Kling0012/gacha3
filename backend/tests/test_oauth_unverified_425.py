"""#425: 提供元でメールの確認が済んでいない外部ログインでは、そのメールのアカウントを作らず、確認コードの流れに回す。"""
from urllib.parse import parse_qs, urlparse

import pytest
from sqlalchemy import select

from app.middleware.rate_limit import _fallback_store
from app.models.billing import AuthIdentity
from app.models.user import User
from tests.test_paid_oauth_20261124 import PROFILES, _flow, prov  # noqa: F401  (prov は fixture)


@pytest.fixture(autouse=True)
def _fresh_rate_limit():
    _fallback_store.clear()
    yield
    _fallback_store.clear()


async def _users(db, email):
    return (await db.execute(select(User).where(User.email == email))).scalars().all()


@pytest.mark.parametrize("p,profile", [
    ("discord", {"id": "D-U1", "email": "victim@example.com", "verified": False, "username": "u"}),
    ("google", {"sub": "G-U1", "email": "victim@example.com", "email_verified": False}),
])
async def test_unverified_email_does_not_create_account(client, db_session, prov, monkeypatch, p, profile):
    sent = []
    monkeypatch.setattr("app.services.email.send_verify_email", lambda to, code, m: sent.append((to, code)) or True)
    PROFILES["u1"] = profile
    cb, _ = await _flow(client, p, "u1", agree_terms="true")
    loc = cb.headers["location"]
    assert "/signup/email?pending=" in loc and "why=unverified" in loc and "access_token" not in cb.cookies
    assert await _users(db_session, "victim@example.com") == []
    assert (await db_session.execute(select(AuthIdentity))).first() is None
    # 自分のメールを入れて確認コードで確かめると、そのメールで作られる
    pend = parse_qs(urlparse(loc).query)["pending"][0]
    r = await client.post("/api/auth/oauth/pending/email", json={"pending": pend, "email": "mine@example.com"})
    assert r.status_code == 200, r.text
    assert sent[-1][0] == "mine@example.com"
    ok = await client.post("/api/auth/oauth/pending/verify", json={"pending": r.json()["pending"], "code": sent[-1][1]})
    assert ok.status_code == 200, ok.text
    assert ok.json()["user"]["email"] == "mine@example.com"
    assert await _users(db_session, "victim@example.com") == []
    (u,) = await _users(db_session, "mine@example.com")
    assert u.email_verified_at is not None


async def test_unverified_email_without_consent_also_goes_to_code(client, db_session, prov):
    PROFILES["u2"] = {"sub": "G-U2", "email": "victim2@example.com", "email_verified": False}
    cb, _ = await _flow(client, "google", "u2")
    loc = cb.headers["location"]
    assert "/signup/email?pending=" in loc and "why=unverified" in loc and "agreed=1" not in loc
    assert await _users(db_session, "victim2@example.com") == []


async def test_verified_email_still_creates(client, db_session, prov):
    PROFILES["u3"] = {"id": "D-U3", "email": "ok@example.com", "verified": True, "username": "ok"}
    cb, _ = await _flow(client, "discord", "u3", agree_terms="true")
    assert "access_token" in cb.cookies
    (u,) = await _users(db_session, "ok@example.com")
    assert u.email_verified_at is not None
