"""OPEN_REGISTRATION=False の時、外部ログインによる新規アカウント作成を全ての経路で拒否する。"""
from urllib.parse import parse_qs, urlparse

import pytest
from fastapi import HTTPException
from sqlalchemy import select

from app.config import settings
from app.middleware.rate_limit import _fallback_store
from app.models.billing import AuthIdentity
from app.models.user import User
from app.routers.oauth import _create
from tests.test_paid_oauth_20261124 import PROFILES, _flow, prov  # noqa: F401  (prov は fixture)


@pytest.fixture(autouse=True)
def _fresh_rate_limit():
    _fallback_store.clear()
    yield
    _fallback_store.clear()


@pytest.fixture
def closed_prov(prov, monkeypatch):
    monkeypatch.setattr(settings, "OPEN_REGISTRATION", False)
    return prov


async def _users(db, email):
    return (await db.execute(select(User).where(User.email == email))).scalars().all()


async def test_closed_registration_blocks_all_oauth_signup_callbacks(client, db_session, closed_prov):
    # 1. Baseline: password registration returns 403
    reg = await client.post("/api/auth/register", json={
        "email": "closed-pw@example.com",
        "password": "password123",
        "agree_terms": True,
    })
    assert reg.status_code == 403
    assert reg.json()["detail"] == "新規登録は受け付けていません"

    # 2. Verified email + agree_terms=true -> /login?oauth=closed, no cookie, no User
    PROFILES["c1"] = {"sub": "G-C1", "email": "closed-g1@example.com", "email_verified": True, "name": "New"}
    cb1, _ = await _flow(client, "google", "c1", agree_terms="true")
    assert cb1.status_code == 302
    assert cb1.headers["location"] == "https://pon.example/login?oauth=closed"
    assert "access_token" not in cb1.cookies
    assert await _users(db_session, "closed-g1@example.com") == []

    # 3. Verified email without agree_terms -> /login?oauth=closed (must not issue /signup/terms token)
    PROFILES["c2"] = {"sub": "G-C2", "email": "closed-g2@example.com", "email_verified": True}
    cb2, _ = await _flow(client, "google", "c2")
    assert cb2.status_code == 302
    assert cb2.headers["location"] == "https://pon.example/login?oauth=closed"
    assert "/signup/terms" not in cb2.headers["location"]
    assert "access_token" not in cb2.cookies
    assert await _users(db_session, "closed-g2@example.com") == []

    # 4. X (no email) + agree_terms=true -> /login?oauth=closed (must not issue /signup/email token)
    PROFILES["c3"] = {"data": {"id": "X-C3", "name": "XUser"}}
    cb3, _ = await _flow(client, "x", "c3", agree_terms="true")
    assert cb3.status_code == 302
    assert cb3.headers["location"] == "https://pon.example/login?oauth=closed"
    assert "/signup/email" not in cb3.headers["location"]
    assert "access_token" not in cb3.cookies

    # 5. Unverified email -> /login?oauth=closed (must not issue /signup/email token)
    PROFILES["c4"] = {"id": "D-C4", "email": "closed-d4@example.com", "verified": False, "username": "u"}
    cb4, _ = await _flow(client, "discord", "c4", agree_terms="true")
    assert cb4.status_code == 302
    assert cb4.headers["location"] == "https://pon.example/login?oauth=closed"
    assert "/signup/email" not in cb4.headers["location"]
    assert "access_token" not in cb4.cookies
    assert await _users(db_session, "closed-d4@example.com") == []

    assert (await db_session.execute(select(AuthIdentity))).first() is None


async def test_closed_registration_blocks_preissued_pending_tokens(client, db_session, prov, monkeypatch):
    sent = []
    monkeypatch.setattr("app.services.email.send_verify_email", lambda to, code, m: sent.append((to, code)) or True)

    # Issue pending tokens while OPEN_REGISTRATION is True
    PROFILES["p-terms"] = {"sub": "G-PT1", "email": "pending-terms@example.com", "email_verified": True}
    cb_terms, _ = await _flow(client, "google", "p-terms")
    terms_pend = parse_qs(urlparse(cb_terms.headers["location"]).query)["pending"][0]

    PROFILES["p-email"] = {"data": {"id": "X-PE1", "name": "X1"}}
    cb_email, _ = await _flow(client, "x", "p-email", agree_terms="true")
    email_pend = parse_qs(urlparse(cb_email.headers["location"]).query)["pending"][0]

    PROFILES["p-verify"] = {"data": {"id": "X-PV1", "name": "X2"}}
    cb_verify, _ = await _flow(client, "x", "p-verify", agree_terms="true")
    verify_pend = parse_qs(urlparse(cb_verify.headers["location"]).query)["pending"][0]
    r_send = await client.post("/api/auth/oauth/pending/email", json={"pending": verify_pend, "email": "pending-verify@example.com"})
    assert r_send.status_code == 200
    verify_key = r_send.json()["pending"]
    verify_code = sent[-1][1]
    sent_before_close = len(sent)

    # Flip OPEN_REGISTRATION to False before completion
    monkeypatch.setattr(settings, "OPEN_REGISTRATION", False)

    r_terms = await client.post("/api/auth/oauth/pending/terms", json={"pending": terms_pend, "agree_terms": True})
    assert r_terms.status_code == 403
    assert r_terms.json()["detail"] == "新規登録は受け付けていません"
    assert "access_token" not in r_terms.cookies

    r_email = await client.post("/api/auth/oauth/pending/email", json={"pending": email_pend, "email": "pending-email@example.com"})
    assert r_email.status_code == 403
    assert r_email.json()["detail"] == "新規登録は受け付けていません"
    assert len(sent) == sent_before_close

    r_verify = await client.post("/api/auth/oauth/pending/verify", json={"pending": verify_key, "code": verify_code})
    assert r_verify.status_code == 403
    assert r_verify.json()["detail"] == "新規登録は受け付けていません"
    assert "access_token" not in r_verify.cookies

    # Defense-in-depth: direct _create call also rejects with 403
    with pytest.raises(HTTPException) as exc:
        await _create(db_session, "direct@example.com", True, "Direct", "google", "G-DIR", None, agreed=True)
    assert exc.value.status_code == 403

    for email in ("pending-terms@example.com", "pending-email@example.com", "pending-verify@example.com", "direct@example.com"):
        assert await _users(db_session, email) == []
    assert (await db_session.execute(select(AuthIdentity))).first() is None


async def test_closed_registration_allows_existing_login_link_and_exists_hint(client, db_session, test_user, test_user_token, closed_prov):
    # 1. Existing unlinked password user with matching verified email still gets oauth=exists
    PROFILES["e1"] = {"sub": "G-E1", "email": test_user.email, "email_verified": True}
    cb_exists, _ = await _flow(client, "google", "e1")
    assert cb_exists.status_code == 302
    assert cb_exists.headers["location"].endswith("/login?oauth=exists")

    # 2. Existing logged-in user can still link an OAuth provider
    client.cookies.set("access_token", test_user_token)
    cb_link, _ = await _flow(client, "google", "e1", mode="link")
    assert cb_link.status_code == 302
    assert cb_link.headers["location"].endswith("/security?oauth=linked")

    # 3. Existing linked user can still log in via OAuth
    client.cookies.clear()
    cb_login, _ = await _flow(client, "google", "e1", next="/plan")
    assert cb_login.status_code == 302
    assert cb_login.headers["location"] == "https://pon.example/plan"
    assert "access_token" in cb_login.cookies
