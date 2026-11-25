"""外部ログインでアカウントを作る時も規約の同意が要る（#306）。提供元への要求は差し替える。"""
from urllib.parse import parse_qs, urlparse

import pytest
from sqlalchemy import select

from app.middleware.rate_limit import _fallback_store
from app.models.billing import AuthIdentity
from app.models.user import User
from tests.test_paid_oauth_20261124 import PROFILES, _flow, prov  # noqa: F401  (prov は fixture)


@pytest.fixture(autouse=True)
def _fresh_rate_limit():
    # 外部ログインの口は 1 分の回数制限があり、手元の数え（redis なし）は試験をまたいで残る
    _fallback_store.clear()
    yield
    _fallback_store.clear()


async def _users(db, email):
    return (await db.execute(select(User).where(User.email == email))).scalars().all()


async def test_google_without_consent_does_not_create(client, db_session, prov):
    PROFILES["t1"] = {"sub": "G-T1", "email": "noagree@example.com", "email_verified": True, "name": "同意なし"}
    cb, _ = await _flow(client, "google", "t1", next="/plan")
    loc = cb.headers["location"]
    assert "/signup/terms?pending=" in loc and "access_token" not in cb.cookies
    assert await _users(db_session, "noagree@example.com") == []
    assert (await db_session.execute(select(AuthIdentity))).first() is None
    pend = parse_qs(urlparse(loc).query)["pending"][0]
    # 同意なしでは作らず、鍵も残る
    no = await client.post("/api/auth/oauth/pending/terms", json={"pending": pend})
    assert no.status_code == 400 and "同意" in no.json()["detail"]
    assert await _users(db_session, "noagree@example.com") == []
    ok = await client.post("/api/auth/oauth/pending/terms", json={"pending": pend, "agree_terms": True})
    assert ok.status_code == 200, ok.text
    body = ok.json()
    assert body["user"]["email"] == "noagree@example.com" and body["next"] == "/plan" and "access_token" in ok.cookies
    (u,) = await _users(db_session, "noagree@example.com")
    assert u.terms_agreed_at is not None and u.email_verified_at is not None and u.password_hash.startswith("!")
    ident = (await db_session.execute(select(AuthIdentity))).scalars().one()
    assert ident.provider == "google" and ident.subject == "G-T1" and ident.user_id == u.id
    # 同じ鍵は 2 回使えない
    again = await client.post("/api/auth/oauth/pending/terms", json={"pending": pend, "agree_terms": True})
    assert again.status_code == 400
    # 2 回目からは同意なしのログインのボタンでそのままログイン（作り直さない）
    cb2, _ = await _flow(client, "google", "t1")
    assert cb2.headers["location"] == "https://pon.example/p" and "access_token" in cb2.cookies
    assert len(await _users(db_session, "noagree@example.com")) == 1


async def test_google_with_consent_creates_and_records(client, db_session, prov):
    PROFILES["t2"] = {"sub": "G-T2", "email": "agree@example.com", "email_verified": True}
    cb, _ = await _flow(client, "google", "t2", agree_terms="true")
    assert cb.headers["location"] == "https://pon.example/p" and "access_token" in cb.cookies
    (u,) = await _users(db_session, "agree@example.com")
    assert u.terms_agreed_at is not None


async def test_link_mode_ignores_consent_and_existing_email_stops(client, db_session, test_user, prov):
    # 同じメールのアカウントがあれば同意の画面へは回さず止める（今まで通り）
    PROFILES["t3"] = {"sub": "G-T3", "email": test_user.email, "email_verified": True}
    cb, _ = await _flow(client, "google", "t3")
    assert cb.headers["location"].endswith("/login?oauth=exists")


async def test_pending_terms_rechecks_email(client, db_session, test_user, prov):
    PROFILES["t4"] = {"sub": "G-T4", "email": "later@example.com", "email_verified": True}
    cb, _ = await _flow(client, "google", "t4")
    pend = parse_qs(urlparse(cb.headers["location"]).query)["pending"][0]
    test_user.email = "later@example.com"  # 同意の画面にいる間に同じメールのアカウントができた
    await db_session.commit()
    r = await client.post("/api/auth/oauth/pending/terms", json={"pending": pend, "agree_terms": True})
    assert r.status_code == 409


async def test_x_no_email_requires_consent(client, db_session, prov, monkeypatch):
    sent = []
    monkeypatch.setattr("app.services.email.send_verify_email", lambda to, code, m: sent.append((to, code)) or True)
    PROFILES["t5"] = {"data": {"id": "X-T5", "name": "えっくす"}}
    cb, _ = await _flow(client, "x", "t5")
    loc = cb.headers["location"]
    assert "/signup/email?pending=" in loc and "agreed=1" not in loc
    pend = parse_qs(urlparse(loc).query)["pending"][0]
    key = (await client.post("/api/auth/oauth/pending/email", json={"pending": pend, "email": "xt5@example.com"})).json()["pending"]
    no = await client.post("/api/auth/oauth/pending/verify", json={"pending": key, "code": sent[-1][1]})
    assert no.status_code == 400 and "同意" in no.json()["detail"]
    assert await _users(db_session, "xt5@example.com") == []
    ok = await client.post("/api/auth/oauth/pending/verify", json={"pending": key, "code": sent[-1][1], "agree_terms": True})
    assert ok.status_code == 200, ok.text
    (u,) = await _users(db_session, "xt5@example.com")
    assert u.terms_agreed_at is not None


async def test_x_no_email_with_consent_from_signup(client, prov):
    PROFILES["t6"] = {"data": {"id": "X-T6"}}
    cb, _ = await _flow(client, "x", "t6", agree_terms="true")
    assert "agreed=1" in cb.headers["location"]
