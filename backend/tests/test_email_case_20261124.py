"""メールの大文字・小文字（2026-11-24 pon の総合確認で見つけた穴）:
同じ宛先を大文字で登録すると 2 つ目のアカウントが作れ、大文字で打つとログインできなかった。"""
import pytest
from unittest.mock import patch, AsyncMock
from httpx import AsyncClient

from app.config import settings
from app.middleware.rate_limit import _fallback_store


@pytest.fixture(autouse=True)
def clear_store():
    _fallback_store.clear()
    yield
    _fallback_store.clear()


async def _register(client, email, username):
    return await client.post("/api/auth/register", json={"agree_terms": True, 
        "email": email, "password": "password123", "username": username})


@pytest.mark.asyncio
async def test_same_address_in_other_case_cannot_register_twice(client: AsyncClient):
    with patch.object(settings, "OPEN_REGISTRATION", True), \
         patch("app.middleware.rate_limit._get_redis", AsyncMock(return_value=None)):
        first = await _register(client, "Case.Owner@example.com", "caseowner")
        again = await _register(client, "case.owner@EXAMPLE.com", "caseowner2")
    assert first.status_code == 201
    assert again.status_code == 400


@pytest.mark.asyncio
async def test_login_ignores_case_of_address(client: AsyncClient):
    with patch.object(settings, "OPEN_REGISTRATION", True), \
         patch("app.middleware.rate_limit._get_redis", AsyncMock(return_value=None)):
        assert (await _register(client, "mixed.case@example.com", "mixedcase")).status_code == 201
        r = await client.post("/api/auth/login", json={"email": "MIXED.CASE@example.com", "password": "password123"})
    assert r.status_code == 200
