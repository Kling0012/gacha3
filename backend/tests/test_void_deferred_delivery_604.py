"""#604: 在庫切れで持ち越した天井の景品を後で渡した引きを取り消すと、持ち越しは「まだ渡していない」に戻り、また渡せる。
戻すと、まだ渡していなければまた「渡した」にする。取り消した後にもう一度渡していたら、戻すを断る。"""
from pathlib import Path

import pytest
import sqlalchemy as sa
from sqlalchemy import select

from app.models.file import File
from app.models.gacha import DeferredPityGrant, GachaDraw
from tests.test_p0_integration import _setup


@pytest.fixture(autouse=True)
def no_rate_limit(monkeypatch):
    from app.middleware import rate_limit as rl

    async def _allow(*a, **k):
        return None
    monkeypatch.setattr(rl, "check_rate_limit", _allow)


async def _stock(db_session, file_id, n):
    f = await db_session.get(File, file_id)
    f.stock_quantity = n
    await db_session.commit()


async def _deferred(db_session):
    db_session.expire_all()
    return [g.status for g in (await db_session.execute(select(DeferredPityGrant).order_by(DeferredPityGrant.id))).scalars().all()]


async def _process(client, base, h):
    r = await client.post(f"{base}/pity-grants/process", headers=h)
    assert r.status_code == 200, r.text
    return r.json()["granted_count"]


async def _delivered(client, db_session, token, pid, tid):
    """天井 3 連・レアの在庫 0 で 3 連 → 持ち越し。在庫を 1 にして渡し、渡した引き（kind="pity"）の id を返す。"""
    base, h, ids = await _setup(client, token, pid)
    assert (await client.patch(base, json={"pity_enabled": True, "pity_count": 3}, headers=h)).status_code == 200
    rare_file = ids["rare"]["file_id"]
    await _stock(db_session, rare_file, 0)
    r = await client.post(f"{base}/roll", json={"target_id": tid, "count": 3}, headers=h)
    assert r.status_code == 200, r.text
    assert await _deferred(db_session) == ["pending"]
    await _stock(db_session, rare_file, 1)
    assert await _process(client, base, h) == 1
    assert await _deferred(db_session) == ["granted"]
    draw_id = await db_session.scalar(
        select(GachaDraw.id).where(GachaDraw.kind == "pity", GachaDraw.target_id == tid).order_by(GachaDraw.id.desc()).limit(1))
    return base, h, rare_file, draw_id


async def test_void_deferred_delivery_returns_to_pending(client, db_session, test_user_token, test_project, test_target):
    pid, tid = test_project.id, test_target.id
    base, h, rare_file, draw_id = await _delivered(client, db_session, test_user_token, pid, tid)
    assert (await client.post(f"/api/projects/{pid}/draws/d{draw_id}/void", headers=h)).status_code == 200
    assert await _deferred(db_session) == ["pending"]
    assert (await db_session.get(File, rare_file)).stock_quantity == 1
    # もう一度「持ち越しを渡す」で渡せる
    assert await _process(client, base, h) == 1
    assert await _deferred(db_session) == ["granted"]


async def test_restore_deferred_delivery_grants_again(client, db_session, test_user_token, test_project, test_target):
    pid, tid = test_project.id, test_target.id
    base, h, rare_file, draw_id = await _delivered(client, db_session, test_user_token, pid, tid)
    assert (await client.post(f"/api/projects/{pid}/draws/d{draw_id}/void", headers=h)).status_code == 200
    r = await client.post(f"/api/projects/{pid}/draws/d{draw_id}/restore", headers=h)
    assert r.status_code == 200, r.text
    assert await _deferred(db_session) == ["granted"]
    assert await _process(client, base, h) == 0
    # もう一度取り消すと、また「まだ渡していない」に戻る
    assert (await client.post(f"/api/projects/{pid}/draws/d{draw_id}/void", headers=h)).status_code == 200
    assert await _deferred(db_session) == ["pending"]


async def test_restore_refused_after_delivering_again(client, db_session, test_user_token, test_project, test_target):
    pid, tid = test_project.id, test_target.id
    base, h, rare_file, draw_id = await _delivered(client, db_session, test_user_token, pid, tid)
    assert (await client.post(f"/api/projects/{pid}/draws/d{draw_id}/void", headers=h)).status_code == 200
    assert await _process(client, base, h) == 1
    await _stock(db_session, rare_file, 5)
    r = await client.post(f"/api/projects/{pid}/draws/d{draw_id}/restore", headers=h)
    assert r.status_code == 409, r.text
    assert "持ち越" in r.json()["detail"]
    d = (await client.get(f"/api/projects/{pid}/draws/d{draw_id}", headers=h)).json()
    assert d["voided"] is True


def test_migration_by_revision():
    """migration deferred_granted_draw_001: deferred_pity_grants に NULL の granted_draw_id を足す。戻すと消える。"""
    from alembic.config import Config
    from alembic.migration import MigrationContext
    from alembic.operations import Operations
    from alembic.script import ScriptDirectory

    backend = Path(__file__).resolve().parents[1]
    cfg = Config(str(backend / "alembic.ini"))
    cfg.set_main_option("script_location", str(backend / "alembic"))
    mig = ScriptDirectory.from_config(cfg).get_revision("deferred_granted_draw_001").module
    eng = sa.create_engine("sqlite://")
    with eng.begin() as c:
        c.exec_driver_sql("CREATE TABLE deferred_pity_grants (id INTEGER PRIMARY KEY, gacha_set_id INTEGER NOT NULL)")
        c.exec_driver_sql("INSERT INTO deferred_pity_grants (id, gacha_set_id) VALUES (1, 7)")
        with Operations.context(MigrationContext.configure(c)):
            mig.upgrade()
        cols = {col["name"]: col["nullable"] for col in sa.inspect(c).get_columns("deferred_pity_grants")}
        assert cols["granted_draw_id"] is True
        assert c.exec_driver_sql("SELECT granted_draw_id FROM deferred_pity_grants").scalar_one() is None
    with eng.begin() as c:
        with Operations.context(MigrationContext.configure(c)):
            mig.downgrade()
        assert "granted_draw_id" not in {col["name"] for col in sa.inspect(c).get_columns("deferred_pity_grants")}
