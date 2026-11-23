"""50同時を受けられる既定のDB接続枠と、503時の書き込み中断を確かめる試験。"""
import logging
from types import SimpleNamespace

import pytest
from sqlalchemy.exc import TimeoutError as SATimeoutError

import app.main as app_main
from app.config import Settings, settings
from app.database import get_db
from tests.test_p0_integration import _setup


def _db_pool_capacity_guard():
    guard = getattr(app_main, "warn_if_db_pool_exceeds_max_connections", None)
    if guard is None:
        pytest.fail("app.main.warn_if_db_pool_exceeds_max_connections が未実装")
    return guard


def _configuration(**overrides):
    values = {
        "WEB_CONCURRENCY": 2,
        "DB_POOL_SIZE": 45,
        "DB_MAX_OVERFLOW": 5,
        "POSTGRES_MAX_CONNECTIONS": 100,
    }
    values.update(overrides)
    return SimpleNamespace(**values)


def _require_setting_fields(*names):
    missing = [name for name in names if name not in Settings.model_fields]
    if missing:
        pytest.fail("Settings に未実装の設定項目があります: " + ", ".join(missing))


def test_default_db_pool_accepts_50_requests_with_one_worker(monkeypatch):
    _require_setting_fields("WEB_CONCURRENCY", "DB_POOL_SIZE", "DB_MAX_OVERFLOW")
    for name in ("WEB_CONCURRENCY", "DB_POOL_SIZE", "DB_MAX_OVERFLOW"):
        monkeypatch.delenv(name, raising=False)

    default_settings = Settings(_env_file=None)

    assert default_settings.WEB_CONCURRENCY == 1
    assert default_settings.DB_POOL_SIZE + default_settings.DB_MAX_OVERFLOW >= 50


def test_default_db_pool_timeout_is_shorter_than_10_seconds(monkeypatch):
    _require_setting_fields("DB_POOL_TIMEOUT")
    monkeypatch.delenv("DB_POOL_TIMEOUT", raising=False)

    default_settings = Settings(_env_file=None)

    assert default_settings.DB_POOL_TIMEOUT < 10.0


def test_env_values_are_used_without_changing_defaults(monkeypatch, tmp_path):
    _require_setting_fields(
        "WEB_CONCURRENCY",
        "DB_POOL_SIZE",
        "DB_MAX_OVERFLOW",
        "DB_POOL_TIMEOUT",
        "POSTGRES_MAX_CONNECTIONS",
    )
    for name in (
        "WEB_CONCURRENCY",
        "DB_POOL_SIZE",
        "DB_MAX_OVERFLOW",
        "DB_POOL_TIMEOUT",
        "POSTGRES_MAX_CONNECTIONS",
    ):
        monkeypatch.delenv(name, raising=False)
    env_file = tmp_path / ".env"
    env_file.write_text(
        "\n".join(
            [
                "WEB_CONCURRENCY=2",
                "DB_POOL_SIZE=13",
                "DB_MAX_OVERFLOW=17",
                "DB_POOL_TIMEOUT=0.25",
                "POSTGRES_MAX_CONNECTIONS=90",
            ]
        )
    )

    configured = Settings(_env_file=str(env_file))

    assert configured.WEB_CONCURRENCY == 2
    assert configured.DB_POOL_SIZE == 13
    assert configured.DB_MAX_OVERFLOW == 17
    assert configured.DB_POOL_TIMEOUT == 0.25
    assert configured.POSTGRES_MAX_CONNECTIONS == 90


def test_pool_capacity_warning_is_logged_when_workers_exceed_reserved_limit(caplog):
    caplog.set_level(logging.WARNING, logger="gacha3.db_pool")
    guard = _db_pool_capacity_guard()

    guard(
        logging.getLogger("gacha3.db_pool"),
        _configuration(DB_POOL_SIZE=46, DB_MAX_OVERFLOW=5),
    )

    assert len(caplog.records) == 1
    assert caplog.records[0].levelno == logging.WARNING


def test_pool_capacity_warning_is_not_logged_at_reserved_limit(caplog):
    caplog.set_level(logging.WARNING, logger="gacha3.db_pool")
    guard = _db_pool_capacity_guard()

    guard(
        logging.getLogger("gacha3.db_pool"),
        _configuration(DB_POOL_SIZE=45, DB_MAX_OVERFLOW=5),
    )

    assert caplog.records == []


async def test_startup_checks_configured_pool_capacity(monkeypatch):
    _require_setting_fields(
        "WEB_CONCURRENCY",
        "DB_POOL_SIZE",
        "DB_MAX_OVERFLOW",
        "POSTGRES_MAX_CONNECTIONS",
    )
    calls = []

    async def refresh_loop():
        return

    def guard(logger, configuration):
        calls.append((logger.name, configuration))

    monkeypatch.setattr(settings, "WEB_CONCURRENCY", 2, raising=False)
    monkeypatch.setattr(settings, "DB_POOL_SIZE", 13, raising=False)
    monkeypatch.setattr(settings, "DB_MAX_OVERFLOW", 17, raising=False)
    monkeypatch.setattr(settings, "POSTGRES_MAX_CONNECTIONS", 90, raising=False)
    monkeypatch.setattr(app_main, "warn_if_db_pool_exceeds_max_connections", guard, raising=False)
    monkeypatch.setattr(app_main.site_secrets, "refresh_loop", refresh_loop)

    async with app_main.lifespan(app_main.app):
        pass

    assert len(calls) == 1
    assert calls[0][1] is settings


async def test_pool_timeout_503_writes_no_draw_records(
    client,
    test_user_token,
    test_project,
    test_target,
    db_session,
):
    base, headers, _ = await _setup(client, test_user_token, test_project.id)
    saved_get_db = app_main.app.dependency_overrides.get(get_db)

    async def busy_get_db():
        raise SATimeoutError("QueuePool limit reached")
        yield

    app_main.app.dependency_overrides[get_db] = busy_get_db
    try:
        response = await client.post(
            f"{base}/roll",
            json={"target_id": test_target.id, "count": 10_000},
            headers=headers,
        )
    finally:
        app_main.app.dependency_overrides[get_db] = saved_get_db

    assert response.status_code == 503
    from app.services import roll_store

    assert (
        await roll_store.count_rolls(db_session, lambda rolls: rolls.c.target_id == test_target.id)
    ) == 0
