"""登録で 100 文字を越える名前を 500 にせず 422 で断る（#493）。"""
from unittest.mock import AsyncMock, patch

import pytest
from sqlalchemy import text

from app.config import settings
from app.middleware.rate_limit import _fallback_store


@pytest.fixture(autouse=True)
def _clean_rate_limit():
    _fallback_store.clear()
    with patch("app.middleware.rate_limit._get_redis", AsyncMock(return_value=None)):
        yield
    _fallback_store.clear()


async def _users_with(db, email):
    return (await db.execute(text("SELECT COUNT(*) FROM users WHERE email = :e"), {"e": email})).scalar()


async def test_invite_register_rejects_long_username(client, db_session, invite_token):
    res = await client.post("/api/auth/invite/register", json={
        "agree_terms": True, "token": invite_token, "password": "password123", "username": "a" * 101,
    })
    assert res.status_code == 422
    assert await _users_with(db_session, "newuser@example.com") == 0
    used = (await db_session.execute(
        text("SELECT used_at FROM invitation_tokens WHERE token = :t"), {"t": invite_token})).scalar()
    assert used is None


async def test_invite_register_accepts_100_chars(client, db_session, invite_token):
    res = await client.post("/api/auth/invite/register", json={
        "agree_terms": True, "token": invite_token, "password": "password123", "username": "a" * 100,
    })
    assert res.status_code == 201, res.text
    assert res.json()["user"]["username"] == "a" * 100


async def test_open_register_rejects_long_username(client, db_session):
    with patch.object(settings, "OPEN_REGISTRATION", True):
        res = await client.post("/api/auth/register", json={
            "agree_terms": True, "email": "long493@example.com", "password": "password123", "username": "b" * 101,
        })
    assert res.status_code == 422
    assert await _users_with(db_session, "long493@example.com") == 0


async def test_admin_create_user_rejects_long_username(client, db_session, super_admin_token):
    res = await client.post("/api/auth/admin/users", json={
        "email": "admin493@example.com", "password": "password123", "username": "c" * 101,
    }, headers={"Authorization": f"Bearer {super_admin_token}"})
    assert res.status_code == 422
    assert await _users_with(db_session, "admin493@example.com") == 0
