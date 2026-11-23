"""止まらない作り（#165・#169、2026-11-22 軽量化）: 接続の枠は設定から・尽きたら 503＋Retry-After で何も書かない・大きな連数でも順番を譲る。"""
from sqlalchemy import func, select
from sqlalchemy.exc import TimeoutError as SATimeoutError

from app.config import settings
from app.database import engine_kwargs, get_db
from app.main import app
from app.models.gacha import GachaRoll
from tests.test_p0_integration import _setup


def test_pool_settings_come_from_config(monkeypatch):
    monkeypatch.setattr(settings, "DB_POOL_SIZE", 7)
    monkeypatch.setattr(settings, "DB_MAX_OVERFLOW", 3)
    monkeypatch.setattr(settings, "DB_POOL_TIMEOUT", 2.5)
    kw = engine_kwargs("postgresql+asyncpg://u:p@db/x")
    assert (kw["pool_size"], kw["max_overflow"], kw["pool_timeout"]) == (7, 3, 2.5)
    assert "pool_size" not in engine_kwargs("sqlite+aiosqlite:///:memory:")


def test_pool_defaults_fit_50_concurrent_and_short_wait():
    f = settings.__class__.model_fields
    assert f["DB_POOL_SIZE"].default + f["DB_MAX_OVERFLOW"].default >= 50
    assert f["DB_POOL_TIMEOUT"].default < 10


def test_pool_budget_warning(monkeypatch):
    from app.database import pool_budget_warning
    monkeypatch.setattr(settings, "DB_POOL_SIZE", 10)
    monkeypatch.setattr(settings, "DB_MAX_OVERFLOW", 10)
    monkeypatch.setattr(settings, "POSTGRES_MAX_CONNECTIONS", 100)
    assert pool_budget_warning(4) is None          # 80 <= 90
    assert "exceeds 90" in pool_budget_warning(5)  # 100 > 90
    monkeypatch.setenv("WEB_CONCURRENCY", "5")
    assert pool_budget_warning() is not None
    monkeypatch.setenv("WEB_CONCURRENCY", "1")
    assert pool_budget_warning() is None


async def test_pool_exhausted_is_503_and_writes_nothing(client, test_user_token, test_project, test_target, db_session):
    base, h, _ = await _setup(client, test_user_token, test_project.id)
    saved = app.dependency_overrides.get(get_db)

    async def busy():
        raise SATimeoutError("QueuePool limit of size 10 overflow 10 reached")
        yield  # pragma: no cover

    app.dependency_overrides[get_db] = busy
    try:
        r = await client.post(f"{base}/roll", json={"target_id": test_target.id, "count": 100}, headers=h)
    finally:
        app.dependency_overrides[get_db] = saved
    assert r.status_code == 503 and r.headers["retry-after"] == "5" and "混み合って" in r.json()["detail"]
    from app.services import roll_store
    n = await roll_store.count_rolls(db_session, lambda L: L.c.target_id == test_target.id)
    assert n == 0
    assert (await client.post(f"{base}/roll", json={"target_id": test_target.id, "count": 3}, headers=h)).status_code == 200


async def test_big_roll_yields_to_event_loop(client, test_user_token, test_project, test_target, monkeypatch):
    import app.services.gacha_engine as ge
    calls = []
    real = ge._yield_loop

    async def counting():
        calls.append(1)
        await real()
    monkeypatch.setattr(ge, "_yield_loop", counting)
    base, h, _ = await _setup(client, test_user_token, test_project.id)
    r = await client.post(f"{base}/roll", json={"target_id": test_target.id, "count": 10_000}, headers=h)
    assert r.status_code == 200 and r.json()["total_rolls"] == 10_000
    assert len(calls) >= 4  # 2000 連ごと
