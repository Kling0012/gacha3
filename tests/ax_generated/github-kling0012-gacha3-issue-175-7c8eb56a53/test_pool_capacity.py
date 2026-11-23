"""既定の接続枠・待ち時間・起動時の接続上限警告・503時の全件ロールバック。"""
import logging

from sqlalchemy import func, select
from sqlalchemy.exc import TimeoutError as SATimeoutError

from app.config import Settings
from app.database import engine_kwargs
from app.main import app, lifespan, settings
from app.models.gacha import GachaRoll


def test_default_pool_capacity_supports_fifty_requests():
    settings_type = type(settings)
    pool_size = settings_type.model_fields["DB_POOL_SIZE"].default
    max_overflow = settings_type.model_fields["DB_MAX_OVERFLOW"].default

    assert pool_size + max_overflow >= 50


def test_default_pool_timeout_is_shorter_than_ten_seconds():
    settings_type = type(settings)

    assert settings_type.model_fields["DB_POOL_TIMEOUT"].default < 10


def test_dot_env_pool_values_are_used_for_postgres(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    (tmp_path / ".env").write_text(
        "DB_POOL_SIZE=13\nDB_MAX_OVERFLOW=17\nDB_POOL_TIMEOUT=2.5\n",
        encoding="utf-8",
    )
    configured = Settings(_env_file=".env")
    monkeypatch.setattr(settings, "DB_POOL_SIZE", configured.DB_POOL_SIZE)
    monkeypatch.setattr(settings, "DB_MAX_OVERFLOW", configured.DB_MAX_OVERFLOW)
    monkeypatch.setattr(settings, "DB_POOL_TIMEOUT", configured.DB_POOL_TIMEOUT)

    kwargs = engine_kwargs("postgresql+asyncpg://example-user@example.com/gacha3")

    assert kwargs["pool_size"] == 13
    assert kwargs["max_overflow"] == 17
    assert kwargs["pool_timeout"] == 2.5


async def test_startup_warns_when_capacity_exceeds_postgres_limit(caplog, monkeypatch):
    configured = Settings(
        _env_file=None,
        DB_POOL_SIZE=50,
        DB_MAX_OVERFLOW=41,
    )
    monkeypatch.setenv("WEB_CONCURRENCY", "2")
    monkeypatch.setattr(settings, "DB_POOL_SIZE", configured.DB_POOL_SIZE)
    monkeypatch.setattr(settings, "DB_MAX_OVERFLOW", configured.DB_MAX_OVERFLOW)

    with caplog.at_level(logging.WARNING):
        async with lifespan(app):
            pass

    warnings = [record for record in caplog.records if record.levelno == logging.WARNING]
    assert any("max_connections" in record.getMessage() for record in warnings)


async def test_startup_does_not_warn_at_postgres_limit_boundary(caplog, monkeypatch):
    configured = Settings(
        _env_file=None,
        DB_POOL_SIZE=50,
        DB_MAX_OVERFLOW=40,
    )
    monkeypatch.setenv("WEB_CONCURRENCY", "1")
    monkeypatch.setattr(settings, "DB_POOL_SIZE", configured.DB_POOL_SIZE)
    monkeypatch.setattr(settings, "DB_MAX_OVERFLOW", configured.DB_MAX_OVERFLOW)

    with caplog.at_level(logging.WARNING):
        async with lifespan(app):
            pass

    warnings = [record for record in caplog.records if record.levelno == logging.WARNING]
    assert not any("max_connections" in record.getMessage() for record in warnings)


async def test_pool_timeout_response_discards_pending_roll(
    client,
    test_user_token,
    test_project,
    test_target,
    db_session,
    monkeypatch,
):
    from tests.test_p0_integration import _setup
    from app.routers import gacha as gacha_router

    base, headers, prizes = await _setup(client, test_user_token, test_project.id)

    async def timeout_after_pending_roll(*args, **kwargs):
        db_session.add(GachaRoll(
            gacha_set_id=int(base.rsplit("/", 1)[1]),
            target_id=test_target.id,
            gacha_prize_id=prizes["common"]["id"],
            roll_number=1,
        ))
        await db_session.flush()
        raise SATimeoutError("example-pool-timeout")

    monkeypatch.setattr(gacha_router, "roll_gacha", timeout_after_pending_roll)
    response = await client.post(
        f"{base}/roll",
        json={"target_id": test_target.id, "count": 10_000},
        headers=headers,
    )

    assert response.status_code == 503
    assert response.headers["retry-after"] == "5"
    count = await db_session.scalar(
        select(func.count(GachaRoll.id)).where(GachaRoll.target_id == test_target.id)
    )
    assert count == 0
