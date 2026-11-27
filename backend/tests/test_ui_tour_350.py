"""画面の上の案内（初回ガイド）の進み具合をアカウントごとに持つ（#350）。"""
import pytest
from unittest.mock import patch, AsyncMock
from httpx import AsyncClient

from app.config import settings
from app.middleware.rate_limit import _fallback_store
from app.utils.security import create_access_token

DEFAULT = {"offer": False, "done": {}, "cur": None}


@pytest.fixture(autouse=True)
def clear_store():
    _fallback_store.clear()
    yield
    _fallback_store.clear()


def _h(tok):
    return {"Authorization": f"Bearer {tok}"}


@pytest.mark.asyncio
async def test_existing_account_gets_default(client: AsyncClient, test_user_token):
    r = await client.get("/api/auth/me", headers=_h(test_user_token))
    assert r.status_code == 200
    assert r.json()["user"]["ui_tour"] == DEFAULT


@pytest.mark.asyncio
async def test_new_account_is_offered(client: AsyncClient):
    with patch.object(settings, "OPEN_REGISTRATION", True), \
         patch("app.middleware.rate_limit._get_redis", AsyncMock(return_value=None)):
        r = await client.post("/api/auth/register", json={"agree_terms": True,
            "email": "tour-new@example.com", "password": "password123", "username": "tour"})
    assert r.status_code == 201
    assert r.json()["user"]["ui_tour"] == {"offer": True, "done": {}, "cur": None}
    tok = create_access_token({"sub": r.json()["user"]["id"]})
    me = await client.get("/api/auth/me", headers=_h(tok))
    assert me.json()["user"]["ui_tour"]["offer"] is True


@pytest.mark.asyncio
async def test_patch_round_trip_and_own_only(client: AsyncClient, test_user_token, test_other_user):
    body = {"offer": False, "done": {"main": True, "run": False},
            "cur": {"id": "gacha", "i": 4, "ctx": {"pid": 12, "gid": 34}}}
    r = await client.patch("/api/auth/me/ui-tour", headers=_h(test_user_token), json=body)
    assert r.status_code == 200 and r.json()["ui_tour"] == body
    assert (await client.get("/api/auth/me", headers=_h(test_user_token))).json()["user"]["ui_tour"] == body
    other = create_access_token({"sub": test_other_user.id})
    assert (await client.get("/api/auth/me", headers=_h(other))).json()["user"]["ui_tour"] == DEFAULT
    # 丸ごと置き換え
    r = await client.patch("/api/auth/me/ui-tour", headers=_h(test_user_token), json={"offer": False, "done": {}, "cur": None})
    assert r.json()["ui_tour"] == DEFAULT


@pytest.mark.asyncio
@pytest.mark.parametrize("body", [
    {"offer": True, "done": {}, "cur": {"id": "nope", "i": 0}},
    {"offer": True, "done": {}, "cur": {"id": "main", "i": -1}},
    {"offer": True, "done": {}, "cur": {"id": "main", "i": 50}},
    {"offer": True, "done": {}, "cur": {"id": "main", "i": 1.5}},
    {"offer": True, "done": {"other": True}, "cur": None},
    {"offer": True, "done": {"main": "yes"}, "cur": None},
    {"offer": "true", "done": {}, "cur": None},
    {"offer": True, "done": {}, "cur": None, "extra": 1},
    {"offer": True, "done": {}, "cur": {"id": "main", "i": 1, "ctx": {"x": "a" * 2100}}},
])
async def test_patch_rejects_bad(client: AsyncClient, test_user_token, body):
    r = await client.patch("/api/auth/me/ui-tour", headers=_h(test_user_token), json=body)
    assert r.status_code == 422
    assert (await client.get("/api/auth/me", headers=_h(test_user_token))).json()["user"]["ui_tour"] == DEFAULT


@pytest.mark.asyncio
async def test_patch_needs_login(client: AsyncClient):
    assert (await client.patch("/api/auth/me/ui-tour", json=DEFAULT)).status_code == 401
