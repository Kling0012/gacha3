"""Redis の回数制限が同じ秒の要求を 1 回と数える不具合の試験。

実際の Redis には触れず、sorted set のメンバーを「メンバー -> スコア」で持つ偽物を使う。
同じ秒でも要求ごとに別のメンバーが入らなければ、zcard が増えないので赤になる。
"""
from collections import defaultdict
from types import SimpleNamespace

import pytest
from fastapi import HTTPException
from httpx import ASGITransport, AsyncClient
from starlette.applications import Starlette
from starlette.middleware import Middleware
from starlette.responses import JSONResponse
from starlette.routing import Route

from app.config import settings
from app.middleware import rate_limit


KEY = "ratelimit:login:203.0.113.9"
LOGIN_URL = "/api/auth/login"
FORGOT_URL = "/api/auth/forgot-password"
RESET_URL = "/api/auth/reset-password"
OTHER_URL = "/api/other"


class FakePipeline:
    def __init__(self, redis: "FakeRedis"):
        self._redis = redis
        self._commands: list[tuple[str, tuple]] = []

    def zremrangebyscore(self, key, minimum, maximum):
        self._commands.append(("zremrangebyscore", (key, minimum, maximum)))
        return self

    def zadd(self, key, mapping):
        self._commands.append(("zadd", (key, mapping)))
        return self

    def zcard(self, key):
        self._commands.append(("zcard", (key,)))
        return self

    def expire(self, key, seconds):
        self._commands.append(("expire", (key, seconds)))
        return self

    async def execute(self):
        results = [self._redis._apply(name, args) for name, args in self._commands]
        self._commands.clear()
        return results


class FakeRedis:
    """sorted set をメンバー -> スコアで持つ最小の偽 Redis。"""

    def __init__(self):
        self.store: dict[str, dict[str, float]] = defaultdict(dict)
        self.expirations: dict[str, int] = {}

    def pipeline(self, *args, **kwargs):
        return FakePipeline(self)

    def members(self, key: str) -> dict[str, float]:
        return dict(self.store.get(key, {}))

    def _apply(self, name: str, args: tuple):
        if name == "zremrangebyscore":
            key, minimum, maximum = args
            self.store[key] = {
                member: score
                for member, score in self.store.get(key, {}).items()
                if not (minimum <= score <= maximum)
            }
            return 0
        if name == "zadd":
            key, mapping = args
            self.store[key].update({str(member): score for member, score in mapping.items()})
            return 1
        if name == "zcard":
            (key,) = args
            return len(self.store.get(key, {}))
        if name == "expire":
            key, seconds = args
            self.expirations[key] = seconds
            return True
        raise AssertionError(f"unexpected redis command: {name}")

    async def zremrangebyscore(self, key, minimum, maximum):
        return self._apply("zremrangebyscore", (key, minimum, maximum))

    async def zadd(self, key, mapping):
        return self._apply("zadd", (key, mapping))

    async def zcard(self, key):
        return self._apply("zcard", (key,))

    async def expire(self, key, seconds):
        return self._apply("expire", (key, seconds))


def _request(host: str = "203.0.113.9") -> SimpleNamespace:
    return SimpleNamespace(client=SimpleNamespace(host=host), headers={})


def _freeze_time(monkeypatch: pytest.MonkeyPatch, clock) -> None:
    monkeypatch.setattr(rate_limit.time, "time", clock)


async def _use_redis(monkeypatch: pytest.MonkeyPatch, redis) -> None:
    async def fake_get_redis():
        return redis

    monkeypatch.setattr(rate_limit, "_get_redis", fake_get_redis)


async def _ok(request):
    return JSONResponse({"ok": True})


def _make_app() -> Starlette:
    routes = [
        Route(url, _ok, methods=["POST"])
        for url in (LOGIN_URL, FORGOT_URL, RESET_URL, OTHER_URL)
    ]
    return Starlette(routes=routes, middleware=[Middleware(rate_limit.RateLimitMiddleware)])


def _app_client(app: Starlette, client_ip: str = "127.0.0.1") -> AsyncClient:
    transport = ASGITransport(app=app, client=(client_ip, 12345))
    return AsyncClient(transport=transport, base_url="http://test")


async def test_redis_same_second_requests_add_one_member_per_request(
    monkeypatch: pytest.MonkeyPatch,
):
    fake_redis = FakeRedis()
    _freeze_time(monkeypatch, lambda: 1_700_000_000.0)

    for _ in range(4):
        limited = await rate_limit._is_rate_limited_redis(fake_redis, KEY, 10)
        assert limited is False

    assert len(fake_redis.members(KEY)) == 4


async def test_redis_same_second_request_at_limit_plus_one_is_limited(
    monkeypatch: pytest.MonkeyPatch,
):
    fake_redis = FakeRedis()
    _freeze_time(monkeypatch, lambda: 1_700_000_000.0)

    results = [
        await rate_limit._is_rate_limited_redis(fake_redis, KEY, 3)
        for _ in range(4)
    ]

    assert results == [False, False, False, True]


async def test_redis_same_second_limit_plus_one_raises_429(
    monkeypatch: pytest.MonkeyPatch,
):
    fake_redis = FakeRedis()
    _freeze_time(monkeypatch, lambda: 1_700_000_000.0)
    await _use_redis(monkeypatch, fake_redis)

    for _ in range(5):
        await rate_limit.check_rate_limit(_request(), 5, "login")

    with pytest.raises(HTTPException) as error:
        await rate_limit.check_rate_limit(_request(), 5, "login")

    assert error.value.status_code == 429


async def test_redis_members_outside_window_are_removed(
    monkeypatch: pytest.MonkeyPatch,
):
    fake_redis = FakeRedis()
    fake_redis.store[KEY] = {"old-a": 100.0, "old-b": 100.5}
    _freeze_time(monkeypatch, lambda: 1000.0)

    limited = await rate_limit._is_rate_limited_redis(fake_redis, KEY, 10, window=60)

    assert limited is False
    assert "old-a" not in fake_redis.members(KEY)
    assert "old-b" not in fake_redis.members(KEY)
    assert len(fake_redis.members(KEY)) == 1


async def test_redis_requests_across_seconds_inside_window_are_summed(
    monkeypatch: pytest.MonkeyPatch,
):
    fake_redis = FakeRedis()
    clock = [1000.0]
    _freeze_time(monkeypatch, lambda: clock[0])

    assert await rate_limit._is_rate_limited_redis(fake_redis, KEY, 2) is False
    clock[0] = 1001.0
    assert await rate_limit._is_rate_limited_redis(fake_redis, KEY, 2) is False
    assert await rate_limit._is_rate_limited_redis(fake_redis, KEY, 2) is True


async def test_memory_same_second_limit_plus_one_raises_429(
    monkeypatch: pytest.MonkeyPatch,
):
    monkeypatch.setattr(rate_limit, "_fallback_store", defaultdict(list))
    _freeze_time(monkeypatch, lambda: 1_700_000_000.0)

    async def no_redis():
        return None

    monkeypatch.setattr(rate_limit, "_get_redis", no_redis)

    for _ in range(3):
        await rate_limit.check_rate_limit(_request(), 3, "login")

    with pytest.raises(HTTPException) as error:
        await rate_limit.check_rate_limit(_request(), 3, "login")

    assert error.value.status_code == 429


async def test_login_endpoint_same_second_limit_plus_one_returns_429(
    monkeypatch: pytest.MonkeyPatch,
):
    fake_redis = FakeRedis()
    _freeze_time(monkeypatch, lambda: 1_700_000_000.0)
    await _use_redis(monkeypatch, fake_redis)
    limit = settings.LOGIN_RATE_LIMIT_PER_MINUTE

    async with _app_client(_make_app()) as client:
        statuses = [
            (await client.post(LOGIN_URL, json={})).status_code
            for _ in range(limit)
        ]
        blocked = await client.post(LOGIN_URL, json={})

    assert statuses == [200] * limit
    assert blocked.status_code == 429


async def test_forgot_password_endpoint_same_second_fourth_request_returns_429(
    monkeypatch: pytest.MonkeyPatch,
):
    fake_redis = FakeRedis()
    _freeze_time(monkeypatch, lambda: 1_700_000_000.0)
    await _use_redis(monkeypatch, fake_redis)

    async with _app_client(_make_app()) as client:
        statuses = [
            (await client.post(FORGOT_URL, json={})).status_code
            for _ in range(4)
        ]

    assert statuses == [200, 200, 200, 429]


async def test_reset_password_endpoint_same_second_sixth_request_returns_429(
    monkeypatch: pytest.MonkeyPatch,
):
    fake_redis = FakeRedis()
    _freeze_time(monkeypatch, lambda: 1_700_000_000.0)
    await _use_redis(monkeypatch, fake_redis)

    async with _app_client(_make_app()) as client:
        statuses = [
            (await client.post(RESET_URL, json={})).status_code
            for _ in range(6)
        ]

    assert statuses == [200, 200, 200, 200, 200, 429]


async def test_other_endpoint_same_second_requests_are_not_limited(
    monkeypatch: pytest.MonkeyPatch,
):
    fake_redis = FakeRedis()
    _freeze_time(monkeypatch, lambda: 1_700_000_000.0)
    await _use_redis(monkeypatch, fake_redis)

    async with _app_client(_make_app()) as client:
        statuses = [
            (await client.post(OTHER_URL, json={})).status_code
            for _ in range(20)
        ]

    assert statuses == [200] * 20


async def test_login_endpoint_same_second_limit_is_per_client_ip(
    monkeypatch: pytest.MonkeyPatch,
):
    fake_redis = FakeRedis()
    _freeze_time(monkeypatch, lambda: 1_700_000_000.0)
    await _use_redis(monkeypatch, fake_redis)
    limit = settings.LOGIN_RATE_LIMIT_PER_MINUTE
    app = _make_app()

    async with _app_client(app, "203.0.113.9") as first:
        for _ in range(limit):
            assert (await first.post(LOGIN_URL, json={})).status_code == 200
        assert (await first.post(LOGIN_URL, json={})).status_code == 429

    async with _app_client(app, "198.51.100.7") as second:
        response = await second.post(LOGIN_URL, json={})

    assert response.status_code == 200
