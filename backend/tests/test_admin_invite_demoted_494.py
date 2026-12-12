"""サイト管理者を外された・止められた人の「サイト管理者の招待」は使えない（#494）。"""
from unittest.mock import AsyncMock, patch

import pytest
from sqlalchemy import text

from app.middleware.rate_limit import _fallback_store


@pytest.fixture(autouse=True)
def _clean_rate_limit():
    _fallback_store.clear()
    with patch("app.middleware.rate_limit._get_redis", AsyncMock(return_value=None)):
        yield
    _fallback_store.clear()


def H(t):
    return {"Authorization": f"Bearer {t}"}


async def _admin_invite(client, token, role="super_admin"):
    r = await client.post("/api/auth/admin/invitations", json={"site_role": role}, headers=H(token))
    assert r.status_code == 201, r.text
    return r.json()["token"]


async def _register(client, tok, email):
    return await client.post("/api/auth/invite/register", json={
        "agree_terms": True, "token": tok, "password": "password123", "email": email,
    })


@pytest.mark.parametrize("change", [
    "UPDATE users SET site_role = 'normal' WHERE id = :u",
    "UPDATE users SET is_active = 0 WHERE id = :u",
])
async def test_super_admin_invite_unusable_after_creator_loses_role(client, db_session, super_admin_user, super_admin_token, change):
    tok = await _admin_invite(client, super_admin_token)
    await db_session.execute(text(change), {"u": super_admin_user.id})
    await db_session.commit()
    db_session.expunge_all()

    v = (await client.get(f"/api/auth/invite/validate?token={tok}")).json()
    r = await _register(client, tok, "comeback494@example.com")

    assert v["valid"] is False
    assert r.status_code == 400
    assert "使えなくなりました" in r.json()["detail"]
    assert await db_session.scalar(text("SELECT COUNT(*) FROM users WHERE email = 'comeback494@example.com'")) == 0
    assert await db_session.scalar(text("SELECT used_at FROM invitation_tokens WHERE token = :t"), {"t": tok}) is None


async def test_super_admin_invite_still_works_while_creator_is_admin(client, db_session, super_admin_token):
    tok = await _admin_invite(client, super_admin_token)
    assert (await client.get(f"/api/auth/invite/validate?token={tok}")).json()["valid"] is True
    r = await _register(client, tok, "newadmin494@example.com")
    assert r.status_code == 201, r.text
    assert r.json()["user"]["site_role"] == "super_admin"


async def test_normal_invite_from_demoted_admin_still_works(client, db_session, super_admin_user, super_admin_token):
    tok = await _admin_invite(client, super_admin_token, role="normal")
    await db_session.execute(text("UPDATE users SET site_role = 'normal' WHERE id = :u"), {"u": super_admin_user.id})
    await db_session.commit()
    r = await _register(client, tok, "plain494@example.com")
    assert r.status_code == 201, r.text
    assert r.json()["user"]["site_role"] == "normal"
