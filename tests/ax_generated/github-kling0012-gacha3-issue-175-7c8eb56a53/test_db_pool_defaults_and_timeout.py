"""既定の DB 接続枠・待ち時間・上限警告と、503 時の無書き込みを確かめる。"""
import logging

from sqlalchemy import func, select
from sqlalchemy.exc import TimeoutError as SATimeoutError

from app.config import Settings, settings
from app.database import engine_kwargs, get_db
from app.main import app, lifespan
from app.models.gacha import GachaRoll
from tests.test_p0_integration import _setup


def test_default_pool_capacity_is_at_least_fifty_connections():
    configured = Settings(_env_file=None)

    capacity = configured.DB_POOL_SIZE + configured.DB_MAX_OVERFLOW

    assert capacity >= 50


def test_default_pool_timeout_is_shorter_than_ten_seconds():
    configured = Settings(_env_file=None)

    assert 0 < configured.DB_POOL_TIMEOUT < 10


def test_explicit_pool_values_are_passed_to_engine(monkeypatch):
    configured = Settings(
        _env_file=None,
        DB_POOL_SIZE=12,
        DB_MAX_OVERFLOW=15,
        DB_POOL_TIMEOUT=3.5,
    )
    monkeypatch.setattr(settings, "DB_POOL_SIZE", configured.DB_POOL_SIZE)
    monkeypatch.setattr(settings, "DB_MAX_OVERFLOW", configured.DB_MAX_OVERFLOW)
    monkeypatch.setattr(settings, "DB_POOL_TIMEOUT", configured.DB_POOL_TIMEOUT)

    kwargs = engine_kwargs("postgresql+asyncpg://postgres@example.com/gacha3")

    assert kwargs["pool_size"] == 12
    assert kwargs["max_overflow"] == 15
    assert kwargs["pool_timeout"] == 3.5


async def test_startup_warns_when_worker_capacity_excludes_ten_connections(
    monkeypatch, caplog
):
    monkeypatch.setenv("WEB_CONCURRENCY", "2")
    monkeypatch.setattr(settings, "DB_POOL_SIZE", 50)
    monkeypatch.setattr(settings, "DB_MAX_OVERFLOW", 20)
    monkeypatch.setenv("POSTGRES_MAX_CONNECTIONS", "100")

    with caplog.at_level(logging.WARNING):
        async with lifespan(app):
            pass

    messages = [record.getMessage() for record in caplog.records]
    assert any("140" in message and "90" in message for message in messages)


async def test_startup_does_not_warn_at_exact_connection_limit(monkeypatch, caplog):
    monkeypatch.setenv("WEB_CONCURRENCY", "2")
    monkeypatch.setattr(settings, "DB_POOL_SIZE", 45)
    monkeypatch.setattr(settings, "DB_MAX_OVERFLOW", 0)
    monkeypatch.setenv("POSTGRES_MAX_CONNECTIONS", "100")

    with caplog.at_level(logging.WARNING):
        async with lifespan(app):
            pass

    messages = [record.getMessage() for record in caplog.records]
    assert not any("DB_POOL_SIZE" in message for message in messages)


async def test_pool_timeout_response_writes_no_rolls(
    client, test_user_token, test_project, test_target, db_session
):
    base, headers, _ = await _setup(client, test_user_token, test_project.id)
    saved_override = app.dependency_overrides[get_db]

    async def exhausted_pool():
        raise SATimeoutError("QueuePool limit reached")
        yield

    app.dependency_overrides[get_db] = exhausted_pool
    try:
        response = await client.post(
            f"{base}/roll",
            json={"target_id": test_target.id, "count": 10_000},
            headers=headers,
        )
    finally:
        app.dependency_overrides[get_db] = saved_override

    assert response.status_code == 503
    roll_count = await db_session.scalar(
        select(func.count()).select_from(GachaRoll).where(
            GachaRoll.target_id == test_target.id
        )
    )
    assert roll_count == 0
