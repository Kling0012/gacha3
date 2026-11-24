from collections import defaultdict
from types import SimpleNamespace

import pytest
from fastapi import HTTPException, Request

from app.middleware import rate_limit


class FakeRedisPipeline:
    def __init__(self, redis):
        self.redis = redis
        self.results = []

    def zremrangebyscore(self, key, minimum, maximum):
        members = self.redis.sorted_sets.get(key, {})
        self.redis.sorted_sets[key] = {
            member: score
            for member, score in members.items()
            if not minimum <= score <= maximum
        }
        self.results.append(True)

    def zadd(self, key, mapping):
        members = self.redis.sorted_sets.setdefault(key, {})
        members.update(mapping)
        self.results.append(len(mapping))

    def zcard(self, key):
        self.results.append(len(self.redis.sorted_sets.get(key, {})))

    def expire(self, key, seconds):
        self.redis.expirations[key] = seconds
        self.results.append(True)

    async def execute(self):
        results = self.results
        self.results = []
        return results


class FakeRedis:
    def __init__(self):
        self.sorted_sets = defaultdict(dict)
        self.expirations = {}

    def pipeline(self):
        return FakeRedisPipeline(self)


def make_request():
    return Request(
        {
            "type": "http",
            "method": "POST",
            "path": "/api/auth/login",
            "client": ("192.0.2.10", 54321),
            "headers": [],
        }
    )


def set_clock(monkeypatch, second):
    clock = SimpleNamespace(time=lambda: second)
    monkeypatch.setattr(rate_limit, "time", clock)


async def call_rate_limits(monkeypatch, redis, limit):
    async def get_redis():
        return redis

    monkeypatch.setattr(rate_limit, "_get_redis", get_redis)
    for _ in range(limit):
        await rate_limit.check_rate_limit(make_request(), limit, "login")


async def test_redis_same_second_limit_plus_one_returns_429(monkeypatch):
    redis = FakeRedis()
    limit = 10
    set_clock(monkeypatch, 1234.0)

    await call_rate_limits(monkeypatch, redis, limit)

    with pytest.raises(HTTPException) as error:
        await rate_limit.check_rate_limit(make_request(), limit, "login")

    assert error.value.status_code == 429


async def test_redis_same_second_requests_use_unique_members(monkeypatch):
    redis = FakeRedis()
    limit = 10
    set_clock(monkeypatch, 1234.0)

    await call_rate_limits(monkeypatch, redis, limit)

    members = redis.sorted_sets["ratelimit:login:192.0.2.10"]
    assert len(members) == limit
    assert len(set(members)) == limit
    assert set(members.values()) == {1234}


async def test_redis_removes_members_outside_window(monkeypatch):
    redis = FakeRedis()
    key = "ratelimit:login:192.0.2.10"
    redis.sorted_sets[key] = {"example-old": 100, "example-current": 150}
    set_clock(monkeypatch, 181.0)

    limited = await rate_limit._is_rate_limited_redis(redis, key, 10, window=60)

    assert limited is False
    assert "example-old" not in redis.sorted_sets[key]
    assert "example-current" in redis.sorted_sets[key]
    assert len(redis.sorted_sets[key]) == 2


async def test_memory_same_second_limit_plus_one_returns_429(monkeypatch):
    limit = 10
    rate_limit._fallback_store.clear()
    set_clock(monkeypatch, 1234.5)

    async def get_redis():
        return None

    monkeypatch.setattr(rate_limit, "_get_redis", get_redis)
    for _ in range(limit):
        await rate_limit.check_rate_limit(make_request(), limit, "login")

    with pytest.raises(HTTPException) as error:
        await rate_limit.check_rate_limit(make_request(), limit, "login")

    assert error.value.status_code == 429
    assert len(rate_limit._fallback_store["ratelimit:login:192.0.2.10"]) == limit
