from types import SimpleNamespace

import pytest
from fastapi import HTTPException

from app.config import settings
from app.middleware import rate_limit


LOGIN_URL = "/api/auth/login"
FORGOT_URL = "/api/auth/forgot-password"
RESET_URL = "/api/auth/reset-password"
EXPECTED_DETAIL = "リクエスト回数が多すぎます。しばらく待ってから再度お試しください。"


class FakePipeline:
    def __init__(self, store: dict[str, set[float]]):
        self.store = store
        self.results = []

    def zremrangebyscore(self, key, minimum, maximum):
        self.store[key] = {score for score in self.store.get(key, set()) if score > maximum}
        self.results.append(None)
        return self

    def zadd(self, key, mapping):
        self.store.setdefault(key, set()).update(mapping.values())
        self.results.append(None)
        return self

    def zcard(self, key):
        self.results.append(len(self.store.get(key, set())))
        return self

    def expire(self, key, seconds):
        self.results.append(None)
        return self

    async def execute(self):
        results = self.results
        self.results = []
        return results


class FakeRedis:
    def __init__(self):
        self.store = {}

    def pipeline(self):
        return FakePipeline(self.store)


def _request() -> SimpleNamespace:
    return SimpleNamespace(client=SimpleNamespace(host="test"), headers={})


@pytest.fixture
def fake_redis() -> FakeRedis:
    return FakeRedis()


@pytest.mark.parametrize(
    ("prefix", "limit"),
    [
        ("login", settings.LOGIN_RATE_LIMIT_PER_MINUTE),
        ("forgot_password", 3),
        ("reset_password", 5),
    ],
)
async def test_check_rate_limit_blocks_request_after_configured_limit(
    fake_redis: FakeRedis,
    monkeypatch: pytest.MonkeyPatch,
    prefix: str,
    limit: int,
):
    current_time = 0

    def fake_time():
        nonlocal current_time
        current_time += 1
        return current_time

    async def use_fake_redis():
        return fake_redis

    monkeypatch.setattr(rate_limit, "_get_redis", use_fake_redis)
    monkeypatch.setattr(rate_limit.time, "time", fake_time)
    request = _request()

    for _ in range(limit):
        await rate_limit.check_rate_limit(request, limit, prefix)

    with pytest.raises(HTTPException) as error:
        await rate_limit.check_rate_limit(request, limit, prefix)

    assert error.value.status_code == 429
    assert error.value.detail == EXPECTED_DETAIL
    assert error.value.headers == {"Retry-After": "60"}


@pytest.mark.parametrize(
    "url",
    [LOGIN_URL, FORGOT_URL, RESET_URL],
)
async def test_middleware_converts_rate_limit_exception_to_429(
    client,
    monkeypatch: pytest.MonkeyPatch,
    url: str,
):
    async def raise_rate_limit(request, limit, prefix):
        raise HTTPException(
            status_code=429,
            detail=EXPECTED_DETAIL,
            headers={"Retry-After": "60"},
        )

    monkeypatch.setattr(rate_limit, "check_rate_limit", raise_rate_limit)

    response = await client.post(url, json={"email": "missing@example.com"})

    assert response.status_code == 429
    assert response.json()["detail"] == EXPECTED_DETAIL
    assert response.headers["Retry-After"] == "60"


async def test_check_rate_limit_allows_login_after_60_second_window(
    fake_redis: FakeRedis,
    monkeypatch: pytest.MonkeyPatch,
):
    key = "ratelimit:login:test"
    fake_redis.store[key] = {1000.0 + index for index in range(10)}

    async def use_fake_redis():
        return fake_redis

    monkeypatch.setattr(rate_limit, "_get_redis", use_fake_redis)
    monkeypatch.setattr(rate_limit.time, "time", lambda: 1059.0)

    with pytest.raises(HTTPException) as error:
        await rate_limit.check_rate_limit(_request(), 10, "login")
    assert error.value.status_code == 429

    monkeypatch.setattr(rate_limit.time, "time", lambda: 1119.000001)
    await rate_limit.check_rate_limit(_request(), 10, "login")
