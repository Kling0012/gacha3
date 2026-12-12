"""この試験だけの隔離。Redis・メールなどの外部に触れず、回数制限の持ち越しも断つ。"""
import pytest


@pytest.fixture(autouse=True)
def isolate_rate_limit(monkeypatch):
    from app.middleware import rate_limit

    async def _no_redis():
        return None

    monkeypatch.setattr(rate_limit, "_get_redis", _no_redis)
    rate_limit._fallback_store.clear()
    yield
    rate_limit._fallback_store.clear()
