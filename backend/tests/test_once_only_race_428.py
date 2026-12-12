"""#428: 一度だけのはずの操作が、同時に送ると何度も通る。
読んだ値で書き戻さず、DB の上の条件付きの UPDATE で決める。
同時の送信は、先に読んだ古い値（同じセッションに残っている行）を持ったまま、ほかの送信が DB を進めた形で作る。"""
import pytest
from sqlalchemy import text

from tests.test_password_reset_attempts import _attempt, _issue_code, no_rate_limit  # noqa: F401  (fixture)


async def test_reset_code_counts_failures_made_by_others(client, test_user, db_session, no_rate_limit):  # noqa: F811
    """ほかの送信が 4 回間違えた後の 1 回で上限に届き、正しいコードも使えなくなる（古い 0 から 1 を書き戻さない）。"""
    token = await _issue_code(db_session, test_user, code="123456")
    assert token.failed_attempts == 0  # このセッションに残る古い値
    await db_session.execute(text("UPDATE password_reset_tokens SET failed_attempts = 4 WHERE id = :i"), {"i": token.id})
    r = await _attempt(client, test_user, code="000000")
    assert r.status_code == 400 and "上限" in r.json()["detail"], r.text
    assert await db_session.scalar(text("SELECT failed_attempts FROM password_reset_tokens WHERE id = :i"), {"i": token.id}) == 5
    assert await db_session.scalar(text("SELECT used_at FROM password_reset_tokens WHERE id = :i"), {"i": token.id}) is not None


async def test_reset_code_not_accepted_after_others_reached_limit(client, test_user, db_session, no_rate_limit):  # noqa: F811
    """読んだ時は 0 回でも、ほかの送信で上限に届いていたら正しいコードでも通さない。"""
    uid = test_user.id
    token = await _issue_code(db_session, test_user, code="123456")
    await db_session.execute(text("UPDATE password_reset_tokens SET failed_attempts = 5 WHERE id = :i"), {"i": token.id})
    r = await _attempt(client, test_user, code="123456")
    assert r.status_code == 400, r.text
    from app.utils.security import verify_password
    pw = await db_session.scalar(text("SELECT password_hash FROM users WHERE id = :i"), {"i": uid})
    assert not verify_password("new-password-123", pw)



async def test_login_lockout_counts_failures_made_by_others(client, test_user, db_session, no_rate_limit, monkeypatch):  # noqa: F811
    """ログインの締め出し: ほかの送信が上限の 1 つ手前まで間違えた後の 1 回で締め出す。"""
    from app.config import settings
    uid = test_user.id
    assert (test_user.failed_login_attempts or 0) == 0  # このセッションに残る古い値
    await db_session.execute(text("UPDATE users SET failed_login_attempts = :n WHERE id = :i"),
                             {"n": settings.MAX_LOGIN_ATTEMPTS - 1, "i": uid})
    r = await client.post("/api/auth/login", json={"email": "test@example.com", "password": "wrongpassword"})
    assert r.status_code == 429, r.text
    row = (await db_session.execute(text("SELECT failed_login_attempts, locked_until FROM users WHERE id = :i"), {"i": uid})).one()
    assert row[0] == settings.MAX_LOGIN_ATTEMPTS and row[1] is not None


async def test_email_code_counts_failures_made_by_others(db_session):
    """メールの確認コード: ほかの送信の失敗も数え、上限で失効させる。"""
    from app.config import settings
    from app.models.billing import EmailVerification
    from app.services import email_verify
    from tests.test_paid_verify_invite_20261124 import _user
    u = await _user(db_session, "race-mail@example.com")
    code = await email_verify.issue(db_session, u.id)
    vid = await db_session.scalar(text("SELECT id FROM email_verifications WHERE user_id = :u"), {"u": u.id})
    v = await db_session.get(EmailVerification, vid)
    await db_session.refresh(v)
    assert v.attempts == 0  # このセッションに 0 回のまま残る
    await db_session.execute(text("UPDATE email_verifications SET attempts = :n WHERE id = :i"),
                             {"n": settings.EMAIL_VERIFY_MAX_ATTEMPTS - 1, "i": vid})
    wrong = "000000" if code != "000000" else "111111"
    with pytest.raises(email_verify.VerifyError, match="上限"):
        await email_verify.check(db_session, u.id, wrong)
    row = (await db_session.execute(text("SELECT attempts, used_at FROM email_verifications WHERE id = :i"), {"i": vid})).one()
    assert row[0] == settings.EMAIL_VERIFY_MAX_ATTEMPTS and row[1] is not None


async def test_email_code_not_accepted_after_others_reached_limit(db_session):
    """読んだ時は 0 回でも、ほかの送信で上限に届いていたら正しいコードでも通さない。"""
    from app.config import settings
    from app.services import email_verify
    from tests.test_paid_verify_invite_20261124 import _user
    u = await _user(db_session, "race-mail2@example.com")
    code = await email_verify.issue(db_session, u.id)
    await db_session.execute(text("UPDATE email_verifications SET attempts = :n WHERE user_id = :u"),
                             {"n": settings.EMAIL_VERIFY_MAX_ATTEMPTS, "u": u.id})
    with pytest.raises(email_verify.VerifyError):
        await email_verify.check(db_session, u.id, code)


async def test_mark_verified_first_only_once(db_session):
    """確認済みにするのは 1 回だけ「はじめて」（ほかの送信が先に確認済みにした後は False）。"""
    from app.services import email_verify
    from tests.test_paid_verify_invite_20261124 import _user
    u = await _user(db_session, "race-mail3@example.com")
    assert u.email_verified_at is None  # このセッションに残る古い値
    await db_session.execute(text("UPDATE users SET email_verified_at = CURRENT_TIMESTAMP WHERE id = :i"), {"i": u.id})
    assert await email_verify.mark_verified(db_session, u) is False
    assert u.email_verified_at is not None


# ---- 招待トークンでの登録（#428）----

async def test_invite_register_refused_when_another_used_it_first(client, db_session, invite_token, monkeypatch):
    """登録の途中で別の登録が同じ招待を使い終えたら、2人目のアカウントは作らない。"""
    from app.models.invitation import InvitationToken
    from app.models.user import User
    from app.routers import auth as auth_router
    from sqlalchemy import select

    real = auth_router.get_user_by_email
    calls = {"n": 0}

    async def racing_lookup(db, email):
        calls["n"] += 1
        if calls["n"] == 1:
            # 同時に走った別の登録が先に招待を使い終えた状態を作る
            await db.execute(text(
                "UPDATE invitation_tokens SET used_at = CURRENT_TIMESTAMP WHERE token = :t"
            ), {"t": invite_token})
        return await real(db, email)

    monkeypatch.setattr(auth_router, "get_user_by_email", racing_lookup)

    res = await client.post("/api/auth/invite/register", json={
        "agree_terms": True, "token": invite_token, "password": "password123", "username": "racer",
    })

    assert res.status_code == 400
    assert "既に使用" in res.json()["detail"]
    count = (await db_session.execute(
        text("SELECT COUNT(*) FROM users WHERE email = 'newuser@example.com'")
    )).scalar()
    assert count == 0
    assert calls["n"] == 1


async def test_invite_register_still_works_and_marks_used(client, db_session, invite_token):
    res = await client.post("/api/auth/invite/register", json={
        "agree_terms": True, "token": invite_token, "password": "password123", "username": "fine",
    })
    assert res.status_code == 201
    row = (await db_session.execute(text(
        "SELECT i.used_at, i.used_by, u.email FROM invitation_tokens i JOIN users u ON u.id = i.used_by "
        "WHERE i.token = :t"), {"t": invite_token})).one()
    assert row.used_at is not None
    assert row.email == "newuser@example.com"


# ---- 招待コードの特典（#428）----

async def test_referral_tickets_granted_only_once_when_verified_twice(db_session):
    """確認が同時に2回走り、片方が古い pending を見ていても、チケットは2枚だけ。"""
    from datetime import datetime, timezone
    from app.models.billing import InviteTicket, Referral
    from app.models.user import User
    from app.services import referrals
    from app.utils.security import hash_password
    from sqlalchemy import func, select

    inviter = User(email="inviter428@example.com", password_hash=hash_password("password123"), is_active=True)
    invitee = User(email="invitee428@example.com", password_hash=hash_password("password123"), is_active=True,
                   email_verified_at=datetime.now(timezone.utc))
    db_session.add_all([inviter, invitee])
    await db_session.commit()
    ref = Referral(inviter_id=inviter.id, invitee_id=invitee.id, status="pending")
    db_session.add(ref)
    await db_session.commit()
    rid = ref.id
    assert ref.status == "pending"  # 古い値を手元に持ったまま

    # 別の確認が先に特典を付け終えた状態を作る
    await db_session.execute(text(
        "UPDATE referrals SET status = 'granted', granted_at = CURRENT_TIMESTAMP WHERE id = :r"), {"r": rid})
    await db_session.execute(text(
        "INSERT INTO invite_tickets (user_id, referral_id, granted_at) VALUES (:a, :r, CURRENT_TIMESTAMP), "
        "(:b, :r, CURRENT_TIMESTAMP)"), {"a": invitee.id, "b": inviter.id, "r": rid})
    await db_session.commit()

    granted = await referrals.grant_on_verify(db_session, invitee)

    assert granted == []
    total = (await db_session.execute(
        text("SELECT COUNT(*) FROM invite_tickets WHERE referral_id = :r"), {"r": rid})).scalar()
    assert total == 2


async def test_referral_tickets_still_granted_once(db_session):
    from datetime import datetime, timezone
    from app.models.billing import Referral
    from app.models.user import User
    from app.services import referrals
    from app.utils.security import hash_password

    inviter = User(email="inviter428b@example.com", password_hash=hash_password("password123"), is_active=True)
    invitee = User(email="invitee428b@example.com", password_hash=hash_password("password123"), is_active=True,
                   email_verified_at=datetime.now(timezone.utc))
    db_session.add_all([inviter, invitee])
    await db_session.commit()
    ref = Referral(inviter_id=inviter.id, invitee_id=invitee.id, status="pending")
    db_session.add(ref)
    await db_session.commit()

    first = await referrals.grant_on_verify(db_session, invitee)
    second = await referrals.grant_on_verify(db_session, invitee)

    assert len(first) == 1
    assert second == []
    row = (await db_session.execute(text(
        "SELECT status, (SELECT COUNT(*) FROM invite_tickets WHERE referral_id = :r) AS n FROM referrals WHERE id = :r"),
        {"r": ref.id})).one()
    assert row.status == "granted" and row.n == 2
