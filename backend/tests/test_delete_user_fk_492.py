"""サイト管理で利用者を消す時、ON DELETE の無い外部キーで指す行を外す（#492）。"""
from datetime import datetime, timedelta, timezone

from sqlalchemy import text

from app.models.gacha import GachaDrawLog
from app.models.listener import Listener
from app.models.password_reset import PasswordResetToken
from app.services.listeners import new_listener
from tests.test_delete_copied_source_446 import fk_on  # noqa: F401


def H(t):
    return {"Authorization": f"Bearer {t}"}


async def _register_with_invite(client, invite_token):
    r = await client.post("/api/auth/invite/register", json={
        "agree_terms": True, "token": invite_token, "password": "password123", "username": "消される人",
    })
    assert r.status_code == 201, r.text
    client.cookies.clear()  # 登録で付いたその人のログインを外し、サイト管理者として呼ぶ
    return r.json()["user"]["id"]


async def test_delete_user_with_invite_reset_listener_and_logs(fk_on, client, db_session, invite_token, test_project, super_admin_token):
    uid = await _register_with_invite(client, invite_token)
    db_session.add(PasswordResetToken(token="t492", user_id=uid, expires_at=datetime.now(timezone.utc) + timedelta(minutes=15)))
    db_session.add(new_listener(uid, "メンバー"))
    # ほかの人のイベントでこの人が直した記録
    db_session.add(GachaDrawLog(project_id=test_project.id, action="void", user_id=uid))
    await db_session.commit()

    r = await client.delete(f"/api/auth/admin/users/{uid}", headers=H(super_admin_token))

    assert r.status_code == 200, r.text
    q = lambda sql: db_session.scalar(text(sql), {"u": uid, "t": invite_token})  # noqa: E731
    assert await q("SELECT COUNT(*) FROM users WHERE id = :u") == 0
    assert await q("SELECT COUNT(*) FROM invitation_tokens WHERE token = :t AND used_by IS NULL AND used_at IS NOT NULL") == 1
    assert await q("SELECT COUNT(*) FROM password_reset_tokens WHERE user_id = :u") == 0
    assert await q("SELECT COUNT(*) FROM listeners WHERE owner_id = :u") == 0
    assert await q("SELECT COUNT(*) FROM gacha_draw_logs WHERE user_id IS NULL AND action = 'void'") == 1


async def test_delete_user_keeps_others_rows(fk_on, client, db_session, test_user, test_other_user, super_admin_token):
    db_session.add(new_listener(test_user.id, "残る人"))
    db_session.add(PasswordResetToken(token="keep492", user_id=test_user.id, expires_at=datetime.now(timezone.utc) + timedelta(minutes=15)))
    await db_session.commit()

    r = await client.delete(f"/api/auth/admin/users/{test_other_user.id}", headers=H(super_admin_token))

    assert r.status_code == 200, r.text
    assert await db_session.scalar(text("SELECT COUNT(*) FROM listeners WHERE owner_id = :u"), {"u": test_user.id}) == 1
    assert await db_session.scalar(text("SELECT COUNT(*) FROM password_reset_tokens WHERE user_id = :u"), {"u": test_user.id}) == 1
