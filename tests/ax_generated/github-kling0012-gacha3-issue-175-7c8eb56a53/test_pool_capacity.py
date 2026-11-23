"""接続の枠の既定値（#175）: 50 同時に足りる既定・短い待ち・起動時の警告・503 で書かない・.env の上書きを保つ。"""
import logging

from sqlalchemy import func, select
from sqlalchemy.exc import TimeoutError as SATimeoutError

from app import database, main
from app.config import Settings, settings
from app.database import get_db
from app.models.gacha import GachaDraw, GachaDrawItem
from app.services import site_secrets
from tests.test_p0_integration import _setup


CONCURRENT_USERS_TARGET = 50
POSTGRES_MAX_CONNECTIONS = 100
HEADROOM = 10


def _pool_warning_records(caplog):
    """起動時の、接続の枠についての警告だけを取り出す。"""
    markers = ("pool", "接続", "max_connections", "db_pool")
    return [
        record.getMessage()
        for record in caplog.records
        if record.levelno >= logging.WARNING
        and any(marker in record.getMessage().lower() for marker in markers)
    ]


async def _noop_refresh_loop():
    """起動時の見回りを止め、試験が DB や外部へ触れないようにする。"""
    return None


def _force_workers(monkeypatch, count: int) -> None:
    """worker 数を env から読む実装でも設定から読む実装でも、同じ値になるようにする。"""
    monkeypatch.setenv("WEB_CONCURRENCY", str(count))
    monkeypatch.setitem(settings.__dict__, "WEB_CONCURRENCY", count)


def test_default_pool_capacity_covers_fifty_concurrent_requests():
    """既定の枠（サイズ＋あふれ）は、worker 1 本で 50 同時の要求に足りる。"""
    fields = Settings.model_fields
    capacity = fields["DB_POOL_SIZE"].default + fields["DB_MAX_OVERFLOW"].default
    assert capacity >= CONCURRENT_USERS_TARGET


def test_default_pool_timeout_is_shorter_than_ten_seconds():
    """枠が尽きて 503 を返すまでの既定の待ちは、10 秒より短い。"""
    default_timeout = Settings.model_fields["DB_POOL_TIMEOUT"].default
    assert 0 < default_timeout < 10


def test_pool_capacity_warning_reports_when_workers_exceed_headroom():
    """worker 数 × 枠が max_connections から 10 本引いた数を超えたら、警告の文を返す。"""
    warning = database.pool_capacity_warning(
        pool_size=20,
        max_overflow=20,
        workers=3,
        max_connections=POSTGRES_MAX_CONNECTIONS,
    )
    assert warning is not None
    assert "120" in warning and str(POSTGRES_MAX_CONNECTIONS - HEADROOM) in warning


def test_pool_capacity_warning_is_none_at_headroom_boundary():
    """ちょうど max_connections から 10 本引いた数なら、超えていないので警告しない。"""
    warning = database.pool_capacity_warning(
        pool_size=45,
        max_overflow=45,
        workers=1,
        max_connections=POSTGRES_MAX_CONNECTIONS,
    )
    assert warning is None


async def test_startup_logs_pool_capacity_warning_when_over_headroom(monkeypatch, caplog):
    """起動時に、worker 数 × 枠が余裕を超えていれば警告をログに出す。"""
    monkeypatch.setattr(settings, "DB_POOL_SIZE", 20)
    monkeypatch.setattr(settings, "DB_MAX_OVERFLOW", 20)
    _force_workers(monkeypatch, 3)
    monkeypatch.setattr(site_secrets, "refresh_loop", _noop_refresh_loop)

    with caplog.at_level(logging.WARNING):
        async with main.lifespan(main.app):
            pass

    warnings = _pool_warning_records(caplog)
    assert any("120" in message and str(POSTGRES_MAX_CONNECTIONS - HEADROOM) in message for message in warnings), warnings


async def test_startup_does_not_warn_when_capacity_fits_headroom(monkeypatch, caplog):
    """余裕に収まる設定では、起動時に接続の枠の警告を出さない。"""
    monkeypatch.setattr(settings, "DB_POOL_SIZE", 30)
    monkeypatch.setattr(settings, "DB_MAX_OVERFLOW", 30)
    _force_workers(monkeypatch, 1)
    monkeypatch.setattr(site_secrets, "refresh_loop", _noop_refresh_loop)

    with caplog.at_level(logging.WARNING):
        async with main.lifespan(main.app):
            pass

    assert _pool_warning_records(caplog) == []


def test_env_file_pool_size_and_overflow_overrides_are_used(monkeypatch, tmp_path):
    """.env で枠のサイズとあふれを指定した設置では、指定した値がそのまま使われる。"""
    env_file = tmp_path / ".env"
    env_file.write_text("DB_POOL_SIZE=7\nDB_MAX_OVERFLOW=3\n", encoding="utf-8")
    for key in ("DB_POOL_SIZE", "DB_MAX_OVERFLOW", "DB_POOL_TIMEOUT"):
        monkeypatch.delenv(key, raising=False)

    loaded = Settings(_env_file=str(env_file))

    assert (loaded.DB_POOL_SIZE, loaded.DB_MAX_OVERFLOW) == (7, 3)


def test_env_file_pool_timeout_override_is_used(monkeypatch, tmp_path):
    """.env で待ち時間を指定した設置では、指定した秒数がそのまま使われる。"""
    env_file = tmp_path / ".env"
    env_file.write_text("DB_POOL_TIMEOUT=2.5\n", encoding="utf-8")
    for key in ("DB_POOL_SIZE", "DB_MAX_OVERFLOW", "DB_POOL_TIMEOUT"):
        monkeypatch.delenv(key, raising=False)

    loaded = Settings(_env_file=str(env_file))

    assert loaded.DB_POOL_TIMEOUT == 2.5


async def test_pool_timeout_is_503_with_retry_after(client, test_user_token, test_project, test_target):
    """枠が尽きた要求は、500 ではなく 503 と Retry-After で返す。"""
    base, headers, _ = await _setup(client, test_user_token, test_project.id)
    saved = main.app.dependency_overrides.get(get_db)

    async def busy():
        raise SATimeoutError("QueuePool limit reached")
        yield  # pragma: no cover

    main.app.dependency_overrides[get_db] = busy
    try:
        response = await client.post(
            f"{base}/roll",
            json={"target_id": test_target.id, "count": 10},
            headers=headers,
        )
    finally:
        main.app.dependency_overrides[get_db] = saved

    assert response.status_code == 503
    assert response.headers["retry-after"] == "5"


async def test_pool_timeout_503_writes_no_roll_or_draw_rows(
    client, test_user_token, test_project, test_target, db_session
):
    """枠が尽きて 503 を返した回は、引いた記録が途中まで書かれない。"""
    base, headers, _ = await _setup(client, test_user_token, test_project.id)
    saved = main.app.dependency_overrides.get(get_db)

    async def busy():
        raise SATimeoutError("QueuePool limit reached")
        yield  # pragma: no cover

    main.app.dependency_overrides[get_db] = busy
    try:
        response = await client.post(
            f"{base}/roll",
            json={"target_id": test_target.id, "count": 10},
            headers=headers,
        )
    finally:
        main.app.dependency_overrides[get_db] = saved

    assert response.status_code == 503
    draws = await db_session.scalar(
        select(func.count()).select_from(GachaDraw).where(GachaDraw.target_id == test_target.id)
    )
    items = await db_session.scalar(
        select(func.count()).select_from(GachaDrawItem).where(GachaDrawItem.target_id == test_target.id)
    )
    assert (draws, items) == (0, 0)
