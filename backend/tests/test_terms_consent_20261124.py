"""登録の時の規約の同意を API でも確かめる（2026-11-24 pon: 同意は画面だけで、API は同意なしでも登録できた）。"""
import pytest
from unittest.mock import patch, AsyncMock
from httpx import AsyncClient
from sqlalchemy import select

from app.config import settings
from app.middleware.rate_limit import _fallback_store
from app.models.user import User


@pytest.fixture(autouse=True)
def clear_store():
    _fallback_store.clear()
    yield
    _fallback_store.clear()


def _open():
    return patch.object(settings, "OPEN_REGISTRATION", True), patch("app.middleware.rate_limit._get_redis", AsyncMock(return_value=None))


@pytest.mark.asyncio
async def test_open_register_requires_consent(client: AsyncClient, db_session):
    a, b = _open()
    with a, b:
        no = await client.post("/api/auth/register", json={"email": "noagree@example.com", "password": "password123"})
        ok = await client.post("/api/auth/register", json={"email": "agree@example.com", "password": "password123", "agree_terms": True})
    assert no.status_code == 400 and "同意" in no.json()["detail"]
    assert ok.status_code == 201
    users = {u.email: u for u in (await db_session.execute(select(User))).scalars()}
    assert "noagree@example.com" not in users
    assert users["agree@example.com"].terms_agreed_at is not None


@pytest.mark.asyncio
async def test_invite_register_requires_consent(client: AsyncClient, super_admin_token: str):
    h = {"Authorization": f"Bearer {super_admin_token}"}
    with patch("app.middleware.rate_limit._get_redis", AsyncMock(return_value=None)):
        inv = await client.post("/api/auth/invitations", json={"expires_in_days": 7}, headers=h)
        assert inv.status_code == 201, inv.text
        token = inv.json()["token"]
        no = await client.post("/api/auth/invite/register", json={"token": token, "email": "inv-no@example.com", "password": "password123"})
        ok = await client.post("/api/auth/invite/register", json={"token": token, "email": "inv-ok@example.com", "password": "password123", "agree_terms": True})
    assert no.status_code == 400 and "同意" in no.json()["detail"]
    assert ok.status_code == 201, ok.text
