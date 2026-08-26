"""
Password reset attempt-limit tests.

A 6-digit reset code has only 10^6 values and the old endpoint counted
failures only per-IP, so a distributed attacker could grind codes for a
known email. The reset token must lock itself after 5 failed code
attempts while still succeeding within the limit.
"""
from datetime import datetime, timedelta, timezone

import pytest
from httpx import AsyncClient

from app.models.password_reset import PasswordResetToken
from app.models.user import User

MAX_ATTEMPTS = 5


@pytest.fixture
def no_rate_limit(monkeypatch):
    """IP レート制限(5回/分)は試行回数のテストと衝突するため無効化する。

    トークン別の試行制限は IP 制限の「補完」が目的で、両者の統合動作は
    このテストの対象外（IP 制限自体は test_login_e2e が担保）。
    """
    from app.middleware import rate_limit as rl

    async def _allow(request, limit, prefix):
        return None

    monkeypatch.setattr(rl, "check_rate_limit", _allow)


async def _issue_code(db_session, user: User, code: str = "123456") -> PasswordResetToken:
    """Create an active reset code directly (forgot-password also mails)."""
    token = PasswordResetToken(
        token=code,
        user_id=user.id,
        expires_at=datetime.now(timezone.utc) + timedelta(minutes=15),
    )
    db_session.add(token)
    await db_session.commit()
    await db_session.refresh(token)
    return token


async def _attempt(client: AsyncClient, user: User, code: str):
    return await client.post(
        "/api/auth/reset-password",
        json={
            "email": user.email,
            "code": code,
            "new_password": "new-password-123",
        },
    )


@pytest.mark.asyncio
async def test_reset_code_locks_after_max_failed_attempts(client, test_user, db_session, no_rate_limit):
    """5回失敗したコードは、正しいコードでも使えなくなる（総当たり防止）"""
    await _issue_code(db_session, test_user, code="123456")

    for _ in range(MAX_ATTEMPTS):
        resp = await _attempt(client, test_user, code="000000")
        assert resp.status_code == 400, resp.text

    # 6回目は「正しい」コードでも失効している
    resp = await _attempt(client, test_user, code="123456")
    assert resp.status_code == 400, resp.text


@pytest.mark.asyncio
async def test_reset_code_succeeds_within_attempt_limit(client, test_user, db_session, no_rate_limit):
    """上限以内なら誤入力を挟んでも正しいコードでリセットできる"""
    await _issue_code(db_session, test_user, code="654321")

    for _ in range(MAX_ATTEMPTS - 1):
        resp = await _attempt(client, test_user, code="000000")
        assert resp.status_code == 400, resp.text

    resp = await _attempt(client, test_user, code="654321")
    assert resp.status_code == 200, resp.text
    # 自動ログインの cookie が発行される
    assert "set-cookie" in resp.headers


@pytest.mark.asyncio
async def test_locked_code_reports_retry_guidance(client, test_user, db_session, no_rate_limit):
    """上限到達の失敗応答は再申請を促すメッセージになる（以降は通常の無効応答）"""
    await _issue_code(db_session, test_user, code="111222")

    resp = None
    for _ in range(MAX_ATTEMPTS):
        resp = await _attempt(client, test_user, code="000000")
        assert resp.status_code == 400, resp.text

    # 5回目の失敗でロック確定 → その応答が案内メッセージを持つ
    assert "試行回数" in resp.json()["detail"]

    # ロック後のリクエストは通常の「無効な認証コード」に戻る（情報漏れなし）
    after = await _attempt(client, test_user, code="111222")
    assert after.status_code == 400
    assert "試行回数" not in after.json()["detail"]


@pytest.mark.asyncio
async def test_newly_issued_code_starts_fresh_after_lockout(client, test_user, db_session, no_rate_limit):
    """失効後に再申請した新しいコードは最初から使える（恒久ロックしない）"""
    old = await _issue_code(db_session, test_user, code="123456")

    for _ in range(MAX_ATTEMPTS):
        await _attempt(client, test_user, code="000000")

    # forgot-password 相当: 旧トークン失効 + 新トークン発行
    old.used_at = datetime.now(timezone.utc)
    await db_session.commit()
    await _issue_code(db_session, test_user, code="999888")

    resp = await _attempt(client, test_user, code="999888")
    assert resp.status_code == 200, resp.text
