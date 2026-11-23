"""#175: 配信者 50 人同時の 1 万連に耐える接続の枠と、枠切れ 503 の記録なし。

既定の接続の枠（DB_POOL_SIZE＋DB_MAX_OVERFLOW）と待ち時間（DB_POOL_TIMEOUT）の
既定値、起動時の警告、503 のとき記録が残らないこと、明示した環境変数が勝つことを確かめる。
"""
import logging

from sqlalchemy.exc import TimeoutError as SATimeoutError

from app.config import Settings, settings
from app.database import get_db
from app.main import app, lifespan
from app.services import roll_store, site_secrets
from tests.test_p0_integration import _setup


_POOL_ENV_NAMES = (
    "DB_POOL_SIZE",
    "DB_MAX_OVERFLOW",
    "DB_POOL_TIMEOUT",
)
_CAPACITY_ENV_NAMES = _POOL_ENV_NAMES + (
    "WEB_CONCURRENCY",
    "DATABASE_MAX_CONNECTIONS",
    "DB_POOL_SAFETY_MARGIN",
)


def _clean_settings(monkeypatch) -> Settings:
    """置いた環境変数に左右されず、素の既定値を読む。"""
    for name in _CAPACITY_ENV_NAMES:
        monkeypatch.delenv(name, raising=False)
    return Settings(_env_file=None)


async def _noop_refresh_loop() -> None:
    """起動時に本物の DB へ触れないよう、秘密の設定の見回りを止める。"""
    return None


class _CommitTimeoutSession:
    """接続を取った後、書き込みを確定する commit で枠切れになるセッション。"""

    def __init__(self, session):
        self._session = session

    def __getattr__(self, name):
        return getattr(self._session, name)

    async def commit(self):
        raise SATimeoutError("QueuePool limit of size 10 overflow 10 reached, connection timed out")


def test_default_pool_capacity_serves_50_concurrent_rolls(monkeypatch):
    """worker 1 本の既定の枠（pool＋overflow）が 50 同時の要求を裁ける数になっている。"""
    s = _clean_settings(monkeypatch)
    assert s.DB_POOL_SIZE + s.DB_MAX_OVERFLOW >= 50


def test_default_pool_timeout_is_shorter_than_ten_seconds(monkeypatch):
    """枠が尽きてから 503 を返すまでの既定の待ちが 10 秒より短い（かつ正の値）。"""
    s = _clean_settings(monkeypatch)
    assert 0 < s.DB_POOL_TIMEOUT < 10


async def test_startup_warns_when_workers_times_pool_exceeds_db_limit(monkeypatch, caplog):
    """worker 数 × 枠が max_connections－安全余白を超えるとき、起動時に警告をログに出す。"""
    assert "WEB_CONCURRENCY" in Settings.model_fields, "worker 数を読む設定 WEB_CONCURRENCY がありません"

    # Dev の postgres は max_connections 100。安全余白 10 を引いた 90 を超える。
    monkeypatch.setattr(settings, "WEB_CONCURRENCY", 2)
    monkeypatch.setattr(settings, "DB_POOL_SIZE", 40)
    monkeypatch.setattr(settings, "DB_MAX_OVERFLOW", 10)  # 2 × 50 = 100
    monkeypatch.setattr(site_secrets, "refresh_loop", _noop_refresh_loop)

    with caplog.at_level(logging.WARNING):
        caplog.clear()
        async with lifespan(app):
            pass

    warnings = [record for record in caplog.records if record.levelno >= logging.WARNING]
    assert warnings, "2 worker × 50 本（上限 90 本）なのに起動時の警告が出ていません"


async def test_startup_does_not_warn_when_pool_fits_db_limit(monkeypatch, caplog):
    """worker 数 × 枠が max_connections－安全余白と等しい（超えない）ときは警告を出さない。"""
    assert "WEB_CONCURRENCY" in Settings.model_fields, "worker 数を読む設定 WEB_CONCURRENCY がありません"

    # 2 × 45 = 90。max_connections 100 － 安全余白 10 と等しいので超えない。
    monkeypatch.setattr(settings, "WEB_CONCURRENCY", 2)
    monkeypatch.setattr(settings, "DB_POOL_SIZE", 30)
    monkeypatch.setattr(settings, "DB_MAX_OVERFLOW", 15)
    monkeypatch.setattr(site_secrets, "refresh_loop", _noop_refresh_loop)

    with caplog.at_level(logging.WARNING):
        caplog.clear()
        async with lifespan(app):
            pass

    warnings = [record for record in caplog.records if record.levelno >= logging.WARNING]
    assert not warnings, f"上限ちょうどなのに警告が出ています: {[r.getMessage() for r in warnings]}"


async def test_pool_timeout_on_commit_returns_503_and_writes_no_rolls(
    client, test_user_token, test_project, test_target, db_session
):
    """引いた記録を確定する commit で枠切れになった回は、503 を返し記録を 1 行も残さない。"""
    base, headers, _ = await _setup(client, test_user_token, test_project.id)
    target_id = test_target.id
    saved = app.dependency_overrides.get(get_db)

    async def busy_session():
        try:
            yield _CommitTimeoutSession(db_session)
        finally:
            # 本物の get_db は close（＝未確定を rollback）してから要求を終える。
            await db_session.rollback()

    app.dependency_overrides[get_db] = busy_session
    try:
        response = await client.post(
            f"{base}/roll", json={"target_id": target_id, "count": 100}, headers=headers
        )
    finally:
        app.dependency_overrides[get_db] = saved

    assert response.status_code == 503
    written = await roll_store.count_rolls(db_session, lambda L: L.c.target_id == target_id)
    assert written == 0


def test_explicit_env_pool_values_are_not_replaced_by_defaults(monkeypatch):
    """.env（環境変数）で指定した枠と待ちは、新しい既定値で上書きされずそのまま使われる。"""
    monkeypatch.setenv("DB_POOL_SIZE", "37")
    monkeypatch.setenv("DB_MAX_OVERFLOW", "13")
    monkeypatch.setenv("DB_POOL_TIMEOUT", "4.5")

    s = Settings(_env_file=None)

    assert (s.DB_POOL_SIZE, s.DB_MAX_OVERFLOW, s.DB_POOL_TIMEOUT) == (37, 13, 4.5)
