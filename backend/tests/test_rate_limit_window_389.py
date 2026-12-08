"""回数制限に窓（秒）と数える単位を渡せる（#389）。渡さなければ今まで通り 60 秒・IP ごと。"""
from unittest.mock import AsyncMock, patch

import pytest
from fastapi import HTTPException
from starlette.requests import Request

from app.middleware.rate_limit import _fallback_store, check_rate_limit


def _req(ip="10.0.0.1"):
    return Request({"type": "http", "method": "POST", "path": "/x", "headers": [], "client": (ip, 1)})


@pytest.fixture(autouse=True)
def _memory():
    _fallback_store.clear()
    with patch("app.middleware.rate_limit._get_redis", AsyncMock(return_value=None)):
        yield
    _fallback_store.clear()


async def test_window_and_ident_are_used():
    for _ in range(2):
        await check_rate_limit(_req(), 2, "w", window=3600, ident="dev-a")
    with pytest.raises(HTTPException) as e:
        await check_rate_limit(_req("10.0.0.2"), 2, "w", window=3600, ident="dev-a")
    assert e.value.status_code == 429 and e.value.headers["Retry-After"] == "3600"
    # 別の単位は別に数える
    await check_rate_limit(_req(), 2, "w", window=3600, ident="dev-b")
    assert all(k.endswith(("dev-a", "dev-b")) for k in _fallback_store)


async def test_default_is_ip_and_60_seconds():
    await check_rate_limit(_req(), 1, "d")
    with pytest.raises(HTTPException) as e:
        await check_rate_limit(_req(), 1, "d")
    assert e.value.headers["Retry-After"] == "60"
    assert list(_fallback_store) == ["ratelimit:d:10.0.0.1"]
    await check_rate_limit(_req("10.0.0.2"), 1, "d")
