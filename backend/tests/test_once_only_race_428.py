"""#428: 一度だけのはずの操作が、同時に送ると何度も通る。
読んだ値で書き戻さず、DB の上の条件付きの UPDATE で決める。
同時の送信は、先に読んだ古い値（同じセッションに残っている行）を持ったまま、ほかの送信が DB を進めた形で作る。"""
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
