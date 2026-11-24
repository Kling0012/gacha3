"""Redis の回数制限が同じ秒の要求を 1 回ずつ数える（#233）。Redis は同じ動きの偽物に差し替える。"""
import asyncio
import pytest
from unittest.mock import patch

from app.middleware.rate_limit import _is_rate_limited_redis


class FakePipe:
    def __init__(self, store):
        self.store, self.ops = store, []

    def zremrangebyscore(self, key, lo, hi):
        self.ops.append(("zrem", key, lo, hi))

    def zadd(self, key, mapping):
        self.ops.append(("zadd", key, mapping))

    def zcard(self, key):
        self.ops.append(("zcard", key))

    def expire(self, key, sec):
        self.ops.append(("expire", key, sec))

    async def execute(self):
        out = []
        for op in self.ops:
            z = self.store.setdefault(op[1], {})
            if op[0] == "zrem":
                for m in [m for m, sc in z.items() if op[2] <= sc <= op[3]]:
                    del z[m]
                out.append(None)
            elif op[0] == "zadd":
                z.update(op[2]); out.append(len(op[2]))
            elif op[0] == "zcard":
                out.append(len(z))
            else:
                out.append(True)
        return out


class FakeRedis:
    def __init__(self):
        self.store = {}

    def pipeline(self):
        return FakePipe(self.store)


@pytest.mark.asyncio
async def test_same_second_requests_are_each_counted():
    r = FakeRedis()
    with patch("app.middleware.rate_limit.time.time", return_value=1_800_000_000.25):
        got = [await _is_rate_limited_redis(r, "ratelimit:login:1.2.3.4", 10) for _ in range(11)]
    assert got == [False] * 10 + [True]


@pytest.mark.asyncio
async def test_old_entries_leave_the_window():
    r = FakeRedis()
    with patch("app.middleware.rate_limit.time.time", return_value=1_800_000_000.0):
        for _ in range(3):
            await _is_rate_limited_redis(r, "k", 3)
    with patch("app.middleware.rate_limit.time.time", return_value=1_800_000_061.0):
        assert await _is_rate_limited_redis(r, "k", 3) is False
    assert len(r.store["k"]) == 1
