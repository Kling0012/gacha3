"""Discord の API の呼び方: GET の短いキャッシュと 429 の出し直し（2026-11-22、ページを開くと 429 に当たっていた）。"""
import httpx
import pytest

from app.config import settings
from app.services import discord_bot as bot


@pytest.fixture
def http(monkeypatch):
    monkeypatch.setattr(settings, "DISCORD_BOT_TOKEN", "t-test")
    bot._cache.clear()
    calls = []
    plan = {"status": [200]}
    real = httpx.AsyncClient

    def handler(req):
        calls.append((req.method, req.url.path))
        st = plan["status"].pop(0) if plan["status"] else 200
        return httpx.Response(st, json={"retry_after": 0.01} if st == 429 else [{"id": "1"}])

    monkeypatch.setattr(bot.httpx, "AsyncClient", lambda **kw: real(transport=httpx.MockTransport(handler), **kw))
    monkeypatch.setattr(bot.asyncio, "sleep", lambda s: _noop())
    yield calls, plan
    bot._cache.clear()


async def _noop():
    return None


async def test_get_cached_and_write_clears(http):
    calls, _ = http
    assert (await bot._request("GET", "/guilds/9/channels"))[0] == 200
    assert (await bot._request("GET", "/guilds/9/channels"))[0] == 200
    assert len(calls) == 1
    await bot._request("POST", "/guilds/9/channels", json_body={"name": "x"})
    await bot._request("GET", "/guilds/9/channels")
    assert [m for m, _ in calls] == ["GET", "POST", "GET"]


async def test_429_retried_once_and_not_cached(http):
    calls, plan = http
    plan["status"] = [429, 200]
    assert (await bot._request("GET", "/guilds/9/roles"))[0] == 200
    assert len(calls) == 2
    plan["status"] = [429, 429]
    bot._cache.clear()
    assert (await bot._request("GET", "/guilds/9/roles"))[0] == 429
    assert (await bot._request("GET", "/guilds/9/roles"))[0] == 200  # 429 は覚えない
