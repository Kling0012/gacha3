"""招待なしの登録 POST /api/auth/register の回数制限（#248）: 同じ IP から 1 分に 6 回目は 429。"""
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


@pytest.mark.asyncio
async def test_open_register_is_rate_limited(client: AsyncClient):
    with patch.object(settings, "OPEN_REGISTRATION", True), \
         patch("app.middleware.rate_limit._get_redis", AsyncMock(return_value=None)):
        codes = []
        for i in range(settings.REGISTER_RATE_LIMIT_PER_MINUTE + 1):
            r = await client.post("/api/auth/register", json={"agree_terms": True, 
                "email": f"open-rate-{i}@example.com", "password": "password123", "username": f"open{i}"})
            codes.append(r.status_code)
    assert codes[:-1] == [201] * settings.REGISTER_RATE_LIMIT_PER_MINUTE
    assert codes[-1] == 429
