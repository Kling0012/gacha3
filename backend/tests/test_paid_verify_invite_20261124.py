"""メール確認・招待コード・チケット（2026-11-24 設計案 v13、q-inviter-cap=B・q-invite-later=B）。"""
from datetime import datetime, timedelta, timezone

import pytest
from sqlalchemy import select

from app.config import settings
from app.models.billing import Entitlement, InviteTicket, Referral, ReferralBlock
from app.models.user import User
from app.services import email_verify, referrals
from app.services import entitlements as ent
from app.utils.security import create_access_token, hash_password


@pytest.fixture
def billing_on(monkeypatch):
    monkeypatch.setattr(settings, "BILLING_ENABLED", True)


@pytest.fixture
def mail(monkeypatch):
    sent = []
    monkeypatch.setattr("app.routers.account.send_verify_email", lambda to, code, m: sent.append((to, code)) or True)
    return sent


async def _user(db, email, verified=False):
    u = User(email=email, password_hash=hash_password("password123"), is_active=True,
             email_verified_at=datetime.now(timezone.utc) if verified else None)
    db.add(u)
    await db.commit()
    await db.refresh(u)
    return u


def H(u):
    return {"Authorization": f"Bearer {create_access_token({'sub': u.id})}"}


async def test_flag_off_all_404(client, test_user_token):
    h = {"Authorization": f"Bearer {test_user_token}"}
    for m, path in [("post", "/api/auth/verify-email/send"), ("get", "/api/me/invite-code"),
                    ("get", "/api/me/tickets"), ("post", "/api/me/tickets/use")]:
        r = await getattr(client, m)(path, headers=h) if m == "get" else await client.post(path, headers=h, json={})
        assert r.status_code == 404, path


async def test_code_shape_and_normalize():
    c = referrals.new_code()
    assert len(c) == 8 and not set(c) & set("O0I1L") and set(c) <= set(referrals.ALPHABET)
    assert len(referrals.ALPHABET) == 31
    assert referrals.normalize(" k7pm-q4xa ") == "K7PMQ4XA"
    assert referrals.display("K7PMQ4XA") == "K7PM-Q4XA"


async def test_verify_then_tickets_both(client, db_session, billing_on, mail):
    inviter = await _user(db_session, "a@example.com", verified=True)
    invitee = await _user(db_session, "b@example.com")
    code = (await client.get("/api/me/invite-code", headers=H(inviter))).json()["code"]
    r = await client.post("/api/me/invite-code", headers=H(invitee), json={"code": code.lower()})
    assert r.json()["status"] == "ok" and r.json()["granted"] == []  # 確認前は付かない
    assert (await client.post("/api/auth/verify-email/send", headers=H(invitee))).json()["sent"]
    to, sent_code = mail[-1]
    assert to == "b@example.com"
    bad = await client.post("/api/auth/verify-email", headers=H(invitee), json={"code": "000000" if sent_code != "000000" else "111111"})
    assert bad.status_code == 400
    ok = await client.post("/api/auth/verify-email", headers=H(invitee), json={"code": sent_code})
    assert ok.json()["verified"] and len(ok.json()["granted"]) == 1
    for u in (inviter, invitee):
        n = len((await db_session.execute(select(InviteTicket).where(InviteTicket.user_id == u.id))).scalars().all())
        assert n == 1
    again = await client.post("/api/me/invite-code", headers=H(invitee), json={"code": code})
    assert again.json()["status"] == "already"  # 1 アカウント 1 回だけ


async def test_self_revoked_not_found(client, db_session, billing_on):
    a = await _user(db_session, "a@example.com")
    b = await _user(db_session, "b@example.com")
    code = (await client.get("/api/me/invite-code", headers=H(a))).json()["code"]
    assert (await client.post("/api/me/invite-code", headers=H(a), json={"code": code})).json()["status"] == "self"
    new = (await client.post("/api/me/invite-code/regenerate", headers=H(a))).json()["code"]
    assert new != code
    assert (await client.post("/api/me/invite-code", headers=H(b), json={"code": code})).json()["status"] == "revoked"
    assert (await client.post("/api/me/invite-code", headers=H(b), json={"code": "ZZZZ-ZZZZ"})).json()["status"] == "not_found"


async def test_cap_20_people_counts_across_regenerate(client, db_session, billing_on, monkeypatch):
    monkeypatch.setattr(settings, "INVITE_CODE_MAX_USES", 2)
    a = await _user(db_session, "a@example.com")
    code = (await client.get("/api/me/invite-code", headers=H(a))).json()["code"]
    for i in range(2):
        u = await _user(db_session, f"u{i}@example.com", verified=True)
        assert (await client.post("/api/me/invite-code", headers=H(u), json={"code": code})).json()["status"] == "ok"
    new = (await client.post("/api/me/invite-code/regenerate", headers=H(a))).json()
    assert new["used"] == 2
    u = await _user(db_session, "u9@example.com", verified=True)
    assert (await client.post("/api/me/invite-code", headers=H(u), json={"code": new["code"]})).json()["status"] == "full"


async def test_inviter_tickets_no_monthly_cap(client, db_session, billing_on):
    a = await _user(db_session, "a@example.com")
    code = (await client.get("/api/me/invite-code", headers=H(a))).json()["code"]
    for i in range(7):  # 月 5 枚の上限は無い（q-inviter-cap=B）
        u = await _user(db_session, f"u{i}@example.com", verified=True)
        await client.post("/api/me/invite-code", headers=H(u), json={"code": code})
    t = (await client.get("/api/me/tickets", headers=H(a))).json()
    assert t["unused"] == 7


async def test_later_entry_no_deadline(client, db_session, billing_on):
    a = await _user(db_session, "a@example.com")
    old = await _user(db_session, "old@example.com", verified=True)
    old.created_at = datetime.now(timezone.utc) - timedelta(days=400)
    await db_session.commit()
    code = (await client.get("/api/me/invite-code", headers=H(a))).json()["code"]
    assert (await client.post("/api/me/invite-code", headers=H(old), json={"code": code})).json()["status"] == "ok"


async def test_deleted_account_recreated_gets_nothing(client, db_session, billing_on, super_admin_token):
    a = await _user(db_session, "a@example.com")
    gone = await _user(db_session, "Gone@example.com")
    r = await client.delete(f"/api/auth/admin/users/{gone.id}", cookies={"access_token": super_admin_token})
    assert r.status_code == 200, r.text
    assert (await db_session.execute(select(ReferralBlock))).scalars().first() is not None
    again = await _user(db_session, "gone@example.com", verified=True)
    code = (await client.get("/api/me/invite-code", headers=H(a))).json()["code"]
    r = await client.post("/api/me/invite-code", headers=H(again), json={"code": code})
    assert r.json()["status"] == "ok" and r.json()["granted"] == []
    ref = (await db_session.execute(select(Referral).where(Referral.invitee_id == again.id))).scalars().one()
    assert ref.status == "blocked"


async def test_use_ticket_gives_500_for_14_days_and_stacks(client, db_session, billing_on):
    u = await _user(db_session, "u@example.com")
    db_session.add_all([InviteTicket(user_id=u.id), InviteTicket(user_id=u.id)])
    await db_session.commit()
    r1 = (await client.post("/api/me/tickets/use", headers=H(u), json={})).json()
    r2 = (await client.post("/api/me/tickets/use", headers=H(u), json={})).json()
    assert r1["mode"] == "entitlement" and r2["starts_at"] == r1["ends_at"]
    assert await ent.tier_of(db_session, u) == 500
    assert (await client.post("/api/me/tickets/use", headers=H(u), json={})).status_code == 400


async def test_code_expires_after_attempts(db_session, test_user):
    code = await email_verify.issue(db_session, test_user.id)
    for _ in range(settings.EMAIL_VERIFY_MAX_ATTEMPTS):
        with pytest.raises(email_verify.VerifyError):
            await email_verify.check(db_session, test_user.id, "x")
    with pytest.raises(email_verify.VerifyError):
        await email_verify.check(db_session, test_user.id, code)  # 正しくても失効済み


async def test_fail_rate_limit(client, db_session, billing_on, monkeypatch):
    monkeypatch.setattr(settings, "INVITE_CODE_FAIL_LIMIT_PER_HOUR", 2)
    referrals._fail_memory.clear()
    monkeypatch.setattr("app.middleware.rate_limit._get_redis", lambda: _none())
    u = await _user(db_session, "u@example.com")
    for _ in range(2):
        assert (await client.post("/api/me/invite-code", headers=H(u), json={"code": "ZZZZZZZZ"})).status_code == 200
    assert (await client.post("/api/me/invite-code", headers=H(u), json={"code": "ZZZZZZZZ"})).status_code == 429


async def _none():
    return None
