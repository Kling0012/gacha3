"""#573: 「好きな物と交換」で渡した景品の引きを取り消すと、その交換の権利は交換待ちに戻り、選び直せる。
戻すと、まだ交換待ちならまた「渡した」にする。取り消した後に同じ権利で別の景品を選んでいたら、戻すを断る。"""
from pathlib import Path

import pytest
import sqlalchemy as sa
from sqlalchemy import select

from app.models.gacha import GachaDraw
from tests.test_p0_integration import _setup


@pytest.fixture(autouse=True)
def no_rate_limit(monkeypatch):
    from app.middleware import rate_limit as rl

    async def _allow(*a, **k):
        return None
    monkeypatch.setattr(rl, "check_rate_limit", _allow)


async def _grants(client, base, h, status=None):
    q = "?status=pending" if status == "pending" else ""
    return (await client.get(f"{base}/pity-grants{q}", headers=h)).json()["items"]


async def _chosen(client, db_session, base, h, tid, prize_id):
    """交換待ちを 1 件作って prize_id を選び、渡した引き（kind="pity"）の id を返す。"""
    g = (await _grants(client, base, h, "pending"))[0]
    r = await client.post(f"{base}/pity-grants/{g['id']}/choose", json={"prize_id": prize_id}, headers=h)
    assert r.status_code == 200, r.text
    db_session.expire_all()
    return g["id"], await db_session.scalar(
        select(GachaDraw.id).where(GachaDraw.kind == "pity", GachaDraw.target_id == tid).order_by(GachaDraw.id.desc()).limit(1))


async def _choice_set(client, token, pid, tid):
    base, h, ids = await _setup(client, token, pid, rules=lambda **k: [
        {"type": "every_n", "index": 0, "every_n": 10, "quantity": 1, "reward": "choice"}])
    r = await client.post(f"{base}/roll", json={"target_id": tid, "count": 10}, headers=h)
    assert r.status_code == 200 and r.json()["pity_pending"] == 1, r.text
    return base, h, ids


async def test_void_delivered_choice_reopens_grant(client, db_session, test_user_token, test_project, test_target):
    pid, tid = test_project.id, test_target.id
    base, h, ids = await _choice_set(client, test_user_token, pid, tid)
    gid, pity_draw = await _chosen(client, db_session, base, h, tid, ids["rare"]["id"])
    assert (await client.post(f"/api/projects/{pid}/draws/d{pity_draw}/void", headers=h)).status_code == 200
    pend = await _grants(client, base, h, "pending")
    assert [g["id"] for g in pend] == [gid]
    assert [(g["id"], g["status"]) for g in await _grants(client, base, h)] == [(gid, "pending")]
    # 選び直せる
    _, again = await _chosen(client, db_session, base, h, tid, ids["common"]["id"])
    assert again != pity_draw
    assert [g["status"] for g in await _grants(client, base, h)] == ["granted"]


async def test_restore_delivered_choice_grants_again(client, db_session, test_user_token, test_project, test_target):
    pid, tid = test_project.id, test_target.id
    base, h, ids = await _choice_set(client, test_user_token, pid, tid)
    gid, pity_draw = await _chosen(client, db_session, base, h, tid, ids["rare"]["id"])
    assert (await client.post(f"/api/projects/{pid}/draws/d{pity_draw}/void", headers=h)).status_code == 200
    r = await client.post(f"/api/projects/{pid}/draws/d{pity_draw}/restore", headers=h)
    assert r.status_code == 200, r.text
    assert await _grants(client, base, h, "pending") == []
    assert [(g["id"], g["status"], g["gacha_prize_id"]) for g in await _grants(client, base, h)] == [(gid, "granted", ids["rare"]["id"])]
    # もう一度取り消すと、また交換待ちに戻る
    assert (await client.post(f"/api/projects/{pid}/draws/d{pity_draw}/void", headers=h)).status_code == 200
    assert [g["id"] for g in await _grants(client, base, h, "pending")] == [gid]


async def test_restore_refused_after_choosing_again(client, db_session, test_user_token, test_project, test_target):
    pid, tid = test_project.id, test_target.id
    base, h, ids = await _choice_set(client, test_user_token, pid, tid)
    _, pity_draw = await _chosen(client, db_session, base, h, tid, ids["rare"]["id"])
    assert (await client.post(f"/api/projects/{pid}/draws/d{pity_draw}/void", headers=h)).status_code == 200
    await _chosen(client, db_session, base, h, tid, ids["common"]["id"])
    r = await client.post(f"/api/projects/{pid}/draws/d{pity_draw}/restore", headers=h)
    assert r.status_code == 409, r.text
    assert "交換" in r.json()["detail"]
    d = (await client.get(f"/api/projects/{pid}/draws/d{pity_draw}", headers=h)).json()
    assert d["voided"] is True


def test_migration_by_revision():
    """migration choice_granted_draw_001: gacha_pity_grants に NULL の granted_draw_id を足す。戻すと消える。"""
    from alembic.config import Config
    from alembic.migration import MigrationContext
    from alembic.operations import Operations
    from alembic.script import ScriptDirectory

    backend = Path(__file__).resolve().parents[1]
    cfg = Config(str(backend / "alembic.ini"))
    cfg.set_main_option("script_location", str(backend / "alembic"))
    mig = ScriptDirectory.from_config(cfg).get_revision("choice_granted_draw_001").module
    eng = sa.create_engine("sqlite://")
    with eng.begin() as c:
        c.exec_driver_sql("CREATE TABLE gacha_pity_grants (id INTEGER PRIMARY KEY, gacha_set_id INTEGER NOT NULL)")
        c.exec_driver_sql("INSERT INTO gacha_pity_grants (id, gacha_set_id) VALUES (1, 7)")
        with Operations.context(MigrationContext.configure(c)):
            mig.upgrade()
        cols = {col["name"]: col["nullable"] for col in sa.inspect(c).get_columns("gacha_pity_grants")}
        assert cols["granted_draw_id"] is True
        assert c.exec_driver_sql("SELECT granted_draw_id FROM gacha_pity_grants").scalar_one() is None
    with eng.begin() as c:
        with Operations.context(MigrationContext.configure(c)):
            mig.downgrade()
        assert "granted_draw_id" not in {col["name"] for col in sa.inspect(c).get_columns("gacha_pity_grants")}
