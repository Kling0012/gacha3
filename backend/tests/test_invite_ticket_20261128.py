"""招待とチケットを最新の決定に合わせる（利用者 2026-11-28 17:27 JST「合わせて」、決定は 11-24 16:27〜16:41 JST）。

- 外部ログインの作成でその場でチケットが付いた人にも「今すぐ使用」を 1 回出す（プランのページへ granted を渡す）。
- 招待リンクから既存のアカウントでログインした人は、プランのページの入力欄にコードを入れて開く。
- 500 のサブスク中にチケットを使い、請求日を延ばせなかった時はチケットを使わずに残す。
- 300 のサブスク中に使うと 500 を 2 週間。1 コード 20 人まで、受け取りは 1 回だけ、招待した側の枚数に上限なし。
"""
from datetime import datetime, timedelta, timezone
from urllib.parse import parse_qs, urlparse

import pytest
from sqlalchemy import func, select

from app.config import settings
from app.models.billing import Entitlement, InviteTicket
from app.models.user import User
from app.services import entitlements as ent
from app.services import oauth
from app.utils.security import create_access_token, hash_password

PROFILES: dict = {}


@pytest.fixture
def billing_on(monkeypatch):
    monkeypatch.setattr(settings, "BILLING_ENABLED", True)


@pytest.fixture
def prov(monkeypatch, billing_on):
    for k, v in {"GOOGLE_CLIENT_ID": "gid", "GOOGLE_CLIENT_SECRET": "gs", "X_CLIENT_ID": "xid", "X_CLIENT_SECRET": "xs",
                 "OAUTH_REDIRECT_BASE": "https://pon.example", "OPEN_REGISTRATION": True}.items():
        monkeypatch.setattr(settings, k, v)
    monkeypatch.setattr("app.middleware.rate_limit._get_redis", _none)

    async def post(url, data, auth=None):
        return 200, {"access_token": "tok-" + data["code"]}

    async def get(url, token):
        return 200, PROFILES[token.removeprefix("tok-")]
    monkeypatch.setattr(oauth, "_post", post)
    monkeypatch.setattr(oauth, "_get", get)
    from app.middleware import rate_limit
    yield
    rate_limit._fallback_store.clear()  # 外部ログインの回数を次の試験に持ち越さない


async def _none():
    return None


async def _user(db, email, verified=False):
    u = User(email=email, password_hash=hash_password("password123"), is_active=True,
             email_verified_at=datetime.now(timezone.utc) if verified else None)
    db.add(u)
    await db.commit()
    await db.refresh(u)
    return u


def H(u):
    return {"Authorization": f"Bearer {create_access_token({'sub': u.id})}"}


async def _code(client, u):
    return (await client.get("/api/me/invite-code", headers=H(u))).json()["code"]


async def _flow(client, p, code, **q):
    r = await client.get(f"/api/auth/oauth/{p}/start", params=q, follow_redirects=False)
    st = parse_qs(urlparse(r.headers["location"]).query)["state"][0]
    return await client.get(f"/api/auth/oauth/{p}/callback", params={"code": code, "state": st}, follow_redirects=False)


async def _tickets(db, uid):
    return int(await db.scalar(select(func.count(InviteTicket.id)).where(InviteTicket.user_id == uid)) or 0)


async def test_google_signup_with_invite_opens_use_now(client, db_session, prov):
    inviter = await _user(db_session, "a@example.com", verified=True)
    code = await _code(client, inviter)
    PROFILES["g1"] = {"sub": "G-1", "email": "new@example.com", "email_verified": True}
    cb = await _flow(client, "google", "g1", agree_terms="true", invite=code)
    loc = urlparse(cb.headers["location"])
    assert loc.path == "/plan", cb.headers["location"]
    tid = int(parse_qs(loc.query)["granted"][0])
    t = await db_session.get(InviteTicket, tid)
    me = (await db_session.execute(select(User).where(User.email == "new@example.com"))).scalars().one()
    assert t.user_id == me.id and t.used_at is None
    assert await _tickets(db_session, inviter.id) == 1


async def test_google_signup_without_invite_keeps_next(client, db_session, prov):
    PROFILES["g2"] = {"sub": "G-2", "email": "plain@example.com", "email_verified": True}
    cb = await _flow(client, "google", "g2", agree_terms="true", next="/p")
    assert cb.headers["location"] == "https://pon.example/p"


async def test_existing_login_with_invite_goes_to_plan_with_code(client, db_session, prov):
    inviter = await _user(db_session, "a@example.com", verified=True)
    code = await _code(client, inviter)
    PROFILES["g3"] = {"sub": "G-3", "email": "old@example.com", "email_verified": True}
    await _flow(client, "google", "g3", agree_terms="true")  # 先に作っておく
    cb = await _flow(client, "google", "g3", invite=code.lower())
    assert cb.headers["location"] == f"https://pon.example/plan?invite={code.replace('-', '')}"
    # 既存のアカウントのログインではコードを使わない
    me = (await db_session.execute(select(User).where(User.email == "old@example.com"))).scalars().one()
    assert await _tickets(db_session, me.id) == 0
    # 変な値は渡さない
    cb2 = await _flow(client, "google", "g3", invite="<script>")
    assert cb2.headers["location"] == "https://pon.example/p"


async def test_x_no_email_signup_returns_granted(client, db_session, prov, monkeypatch):
    sent = []
    monkeypatch.setattr("app.services.email.send_verify_email", lambda to, code, m: sent.append(code) or True)
    inviter = await _user(db_session, "a@example.com", verified=True)
    code = await _code(client, inviter)
    PROFILES["x1"] = {"data": {"id": "X-1", "name": "えっくす"}}
    cb = await _flow(client, "x", "x1", agree_terms="true", invite=code)
    pend = parse_qs(urlparse(cb.headers["location"]).query)["pending"][0]
    key = (await client.post("/api/auth/oauth/pending/email", json={"pending": pend, "email": "x@example.com"})).json()["pending"]
    ok = (await client.post("/api/auth/oauth/pending/verify", json={"pending": key, "code": sent[-1]})).json()
    assert len(ok["granted"]) == 1 and ok["next"] == f"/plan?granted={ok['granted'][0]}"


async def test_ticket_on_500_sub_extend_failure_keeps_ticket(client, db_session, billing_on, monkeypatch):
    u = await _user(db_session, "u@example.com", verified=True)
    now = datetime.now(timezone.utc)
    db_session.add(Entitlement(user_id=u.id, tier=500, source="subscription", starts_at=now - timedelta(days=1),
                               ends_at=now + timedelta(days=10), ref_id="sub_1"))
    db_session.add(InviteTicket(user_id=u.id))
    await db_session.commit()

    async def fail(db, user, days):
        return False
    monkeypatch.setattr("app.services.billing_hooks.extend_subscription", fail)
    r = await client.post("/api/me/tickets/use", headers=H(u), json={})
    assert r.status_code == 502
    left = (await client.get("/api/me/tickets", headers=H(u))).json()
    assert left["unused"] == 1  # 使わずに残す
    rows = (await db_session.execute(select(Entitlement).where(Entitlement.user_id == u.id, Entitlement.source == "ticket"))).scalars().all()
    assert rows == []


async def test_ticket_on_300_sub_gives_500_for_two_weeks(client, db_session, billing_on):
    u = await _user(db_session, "u@example.com", verified=True)
    now = datetime.now(timezone.utc)
    db_session.add(Entitlement(user_id=u.id, tier=300, source="subscription", starts_at=now - timedelta(days=1),
                               ends_at=now + timedelta(days=30), ref_id="sub_3"))
    db_session.add(InviteTicket(user_id=u.id))
    await db_session.commit()
    assert await ent.tier_of(db_session, u) == 300
    r = (await client.post("/api/me/tickets/use", headers=H(u), json={})).json()
    assert r["mode"] == "entitlement"
    assert await ent.tier_of(db_session, u) == 500
    assert await ent.tier_of(db_session, u, now + timedelta(days=13, hours=23)) == 500
    assert await ent.tier_of(db_session, u, now + timedelta(days=14, hours=1)) == 300


async def test_twenty_people_then_stop_once_each_no_inviter_cap(client, db_session, billing_on):
    assert settings.INVITE_CODE_MAX_USES == 20 and settings.INVITE_TICKET_DAYS == 14
    inviter = await _user(db_session, "a@example.com", verified=True)
    code = await _code(client, inviter)
    for i in range(20):
        v = await _user(db_session, f"v{i}@example.com", verified=True)
        r = (await client.post("/api/me/invite-code", headers=H(v), json={"code": code})).json()
        assert r["status"] == "ok" and len(r["granted"]) == 1, (i, r)
    late = await _user(db_session, "v20@example.com", verified=True)
    assert (await client.post("/api/me/invite-code", headers=H(late), json={"code": code})).json()["status"] == "full"
    # 招待した側は 20 枚。月の枚数・保有枚数の上限は無い
    assert (await client.get("/api/me/tickets", headers=H(inviter))).json()["unused"] == 20
    # 受け取りは 1 アカウント 1 回だけ（別のコードでも）
    other = await _user(db_session, "b@example.com", verified=True)
    v0 = (await db_session.execute(select(User).where(User.email == "v0@example.com"))).scalars().one()
    again = (await client.post("/api/me/invite-code", headers=H(v0), json={"code": await _code(client, other)})).json()
    assert again["status"] == "already"
