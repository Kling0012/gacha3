"""#445: 引いた回を取り消すと、その回で使った配ポスの特典と、まだ使っていない天井の権利も外れる。戻すと元に戻る。"""
from pathlib import Path

import pytest
import sqlalchemy as sa
from sqlalchemy import select

from app.models.distribution import DistributionBonusUse
from app.models.file import File
from app.models.gacha import DeferredPityGrant
from tests.test_haipos_once_120 import _set as _haipos_set
from tests.test_p0_integration import _setup


@pytest.fixture(autouse=True)
def no_rate_limit(monkeypatch):
    from app.middleware import rate_limit as rl

    async def _allow(*a, **k):
        return None
    monkeypatch.setattr(rl, "check_rate_limit", _allow)


async def _pending(client, base, h):
    return (await client.get(f"{base}/pity-grants?status=pending", headers=h)).json()["items"]


async def test_void_haipos_draw_frees_bonus(client, test_user_token):
    h = {"Authorization": f"Bearer {test_user_token}"}
    pid, sid, tid = await _haipos_set(client, h)
    url = f"/api/projects/{pid}/gacha-sets/{sid}"
    r1 = await client.post(f"{url}/roll", json={"target_id": tid, "count": 1, "haipos": True}, headers=h)
    assert r1.status_code == 200, r1.text
    ref = f"d{r1.json()['draw_id']}"
    assert (await client.post(f"/api/projects/{pid}/draws/{ref}/void", headers=h)).status_code == 200
    # 取り消した後は、もう一度その特典で引ける
    r2 = await client.post(f"{url}/roll", json={"target_id": tid, "count": 1, "haipos": True}, headers=h)
    assert r2.status_code == 200, r2.text
    assert r2.json()["haipos_rolls"] == 2
    # 使い直した後に最初の回を戻すと、1 人 1 回を超えるので断る
    r = await client.post(f"/api/projects/{pid}/draws/{ref}/restore", headers=h)
    assert r.status_code == 409, r.text
    assert "配ポス" in r.json()["detail"]


async def test_restore_haipos_draw_uses_bonus_again(client, db_session, test_user_token):
    h = {"Authorization": f"Bearer {test_user_token}"}
    pid, sid, tid = await _haipos_set(client, h)
    url = f"/api/projects/{pid}/gacha-sets/{sid}"
    r1 = await client.post(f"{url}/roll", json={"target_id": tid, "count": 1, "haipos": True}, headers=h)
    draw_id = r1.json()["draw_id"]
    assert (await client.post(f"/api/projects/{pid}/draws/d{draw_id}/void", headers=h)).status_code == 200
    assert (await client.post(f"/api/projects/{pid}/draws/d{draw_id}/restore", headers=h)).status_code == 200
    rows = (await db_session.execute(select(DistributionBonusUse).where(DistributionBonusUse.gacha_set_id == sid))).scalars().all()
    assert [(r.target_id, r.draw_id) for r in rows] == [(tid, draw_id)]
    r2 = await client.post(f"{url}/roll", json={"target_id": tid, "count": 1, "haipos": True}, headers=h)
    assert r2.status_code == 409, r2.text


async def test_void_choice_pity_draw_removes_unused_grant(client, test_user_token, test_project, test_target):
    base, h, _ = await _setup(client, test_user_token, test_project.id, rules=lambda **k: [
        {"type": "every_n", "index": 0, "every_n": 10, "quantity": 1, "reward": "choice"}])
    pid = test_project.id
    d1 = (await client.post(f"{base}/roll", json={"target_id": test_target.id, "count": 10}, headers=h)).json()
    assert d1["pity_pending"] == 1
    assert (await client.post(f"/api/projects/{pid}/draws/d{d1['draw_id']}/void", headers=h)).status_code == 200
    assert await _pending(client, base, h) == []
    d2 = (await client.post(f"{base}/roll", json={"target_id": test_target.id, "count": 10}, headers=h)).json()
    # 払った 10 回分に、選べる権利は 1 つ
    assert d2["pity_pending"] == 1
    assert len(await _pending(client, base, h)) == 1
    # 取り消した権利は「すべて」の一覧にも出ない
    allg = (await client.get(f"{base}/pity-grants", headers=h)).json()["items"]
    assert [g["status"] for g in allg] == ["pending"]
    # 戻すと、その回の権利も戻る
    assert (await client.post(f"/api/projects/{pid}/draws/d{d1['draw_id']}/restore", headers=h)).status_code == 200
    assert len(await _pending(client, base, h)) == 2


async def test_void_keeps_chosen_grant(client, test_user_token, test_project, test_target):
    base, h, ids = await _setup(client, test_user_token, test_project.id, rules=lambda **k: [
        {"type": "every_n", "index": 0, "every_n": 10, "quantity": 1, "reward": "choice"}])
    d1 = (await client.post(f"{base}/roll", json={"target_id": test_target.id, "count": 10}, headers=h)).json()
    g = (await _pending(client, base, h))[0]
    assert (await client.post(f"{base}/pity-grants/{g['id']}/choose", json={"prize_id": ids["rare"]["id"]}, headers=h)).status_code == 200
    assert (await client.post(f"/api/projects/{test_project.id}/draws/d{d1['draw_id']}/void", headers=h)).status_code == 200
    allg = (await client.get(f"{base}/pity-grants", headers=h)).json()["items"]
    # もう選んで渡した権利はそのまま
    assert [g2["status"] for g2 in allg] == ["granted"]


async def test_void_draw_voids_deferred_pity(client, db_session, test_user_token, test_project, test_target):
    base, h, ids = await _setup(client, test_user_token, test_project.id)
    r = await client.patch(base, json={"pity_enabled": True, "pity_count": 3}, headers=h)
    assert r.status_code == 200, r.text
    rare_file = await db_session.get(File, ids["rare"]["file_id"])
    rare_file.stock_quantity = 0
    await db_session.commit()
    pid = test_project.id

    async def deferred():
        db_session.expire_all()
        return [(g.gacha_prize_id, g.status) for g in (await db_session.execute(
            select(DeferredPityGrant).order_by(DeferredPityGrant.id))).scalars().all()]

    d1 = (await client.post(f"{base}/roll", json={"target_id": test_target.id, "count": 3}, headers=h)).json()
    assert await deferred() == [(ids["rare"]["id"], "pending")]
    assert (await client.post(f"/api/projects/{pid}/draws/d{d1['draw_id']}/void", headers=h)).status_code == 200
    assert await deferred() == [(ids["rare"]["id"], "voided")]
    # 取り消した回の分は、在庫が戻っても後から渡さない
    rare_file = await db_session.get(File, ids["rare"]["file_id"])
    rare_file.stock_quantity = 5
    await db_session.commit()
    res = await client.post(f"{base}/pity-grants/process", headers=h)
    assert res.status_code == 200, res.text
    assert res.json()["granted_count"] == 0
    # 戻すと、またあとで渡す分に入る
    assert (await client.post(f"/api/projects/{pid}/draws/d{d1['draw_id']}/restore", headers=h)).status_code == 200
    assert await deferred() == [(ids["rare"]["id"], "pending")]


async def test_redraw_after_void_reuses_deferred_row(client, db_session, test_user_token, test_project, test_target):
    base, h, ids = await _setup(client, test_user_token, test_project.id)
    assert (await client.patch(base, json={"pity_enabled": True, "pity_count": 3}, headers=h)).status_code == 200
    rare_file = await db_session.get(File, ids["rare"]["file_id"])
    rare_file.stock_quantity = 0
    await db_session.commit()
    d1 = (await client.post(f"{base}/roll", json={"target_id": test_target.id, "count": 3}, headers=h)).json()
    assert (await client.post(f"/api/projects/{test_project.id}/draws/d{d1['draw_id']}/void", headers=h)).status_code == 200
    d2 = (await client.post(f"{base}/roll", json={"target_id": test_target.id, "count": 3}, headers=h)).json()
    db_session.expire_all()
    rows = (await db_session.execute(select(DeferredPityGrant))).scalars().all()
    # 同じ景品は 1 行。引き直した回の分として待つ
    assert [(g.status, g.draw_id) for g in rows] == [("pending", d2["draw_id"])]


async def test_local_import_links_grant_and_bonus_to_draw(client, db_session, test_user_token):
    """端末から取り込んだ引きも、取り消すと交換の権利と配ポスの使用が外れる。"""
    from tests.test_local_import_fixes import _doc
    h = {"Authorization": f"Bearer {test_user_token}"}
    doc = _doc()
    doc["gachas"][0]["free_roll_count"] = 1
    doc["draws"][0].update({"paid_rolls": 1, "haipos_rolls": 0})
    doc["draws"][1].update({"paid_rolls": 1, "haipos_rolls": 1})
    r = await client.post("/api/projects/import/local", json=doc, headers=h)
    assert r.status_code == 201, r.text
    m = r.json()
    pid, sid = m["project_id"], m["id_mappings"]["gachas"]["g1"]
    base = f"/api/projects/{pid}/gacha-sets/{sid}"
    uses = (await db_session.execute(select(DistributionBonusUse).where(DistributionBonusUse.gacha_set_id == sid))).scalars().all()
    assert len(uses) == 1 and uses[0].draw_id is not None
    grants = await _pending(client, base, h)
    assert len(grants) == 1
    # 配ポスを使った引き（d1）と、交換の権利を作った引き（d2）を取り消す
    assert (await client.post(f"/api/projects/{pid}/draws/d{uses[0].draw_id}/void", headers=h)).status_code == 200
    db_session.expire_all()
    assert (await db_session.execute(select(DistributionBonusUse).where(DistributionBonusUse.gacha_set_id == sid))).first() is None
    hist = (await client.get(f"/api/projects/{pid}/gacha-history?page_size=50", headers=h)).json()["items"]
    other = {i["draw_ref"] for i in hist} - {f"d{uses[0].draw_id}"}
    assert len(other) == 1
    assert (await client.post(f"/api/projects/{pid}/draws/{other.pop()}/void", headers=h)).status_code == 200
    assert await _pending(client, base, h) == []


def test_migration_by_revision():
    """migration x1_draw_links_001: 3 つの表に NULL の draw_id を足し、今ある行は NULL。戻すと消える。"""
    from alembic.config import Config
    from alembic.migration import MigrationContext
    from alembic.operations import Operations
    from alembic.script import ScriptDirectory

    backend = Path(__file__).resolve().parents[1]
    cfg = Config(str(backend / "alembic.ini"))
    cfg.set_main_option("script_location", str(backend / "alembic"))
    mig = ScriptDirectory.from_config(cfg).get_revision("x1_draw_links_001").module
    tables = ("distribution_bonus_uses", "gacha_pity_grants", "deferred_pity_grants")
    eng = sa.create_engine("sqlite://")
    with eng.begin() as c:
        for t in tables:
            c.exec_driver_sql(f"CREATE TABLE {t} (id INTEGER PRIMARY KEY, gacha_set_id INTEGER NOT NULL)")
            c.exec_driver_sql(f"INSERT INTO {t} (id, gacha_set_id) VALUES (1, 7)")
        with Operations.context(MigrationContext.configure(c)):
            mig.upgrade()
        for t in tables:
            cols = {col["name"]: col["nullable"] for col in sa.inspect(c).get_columns(t)}
            assert cols["draw_id"] is True
            assert c.exec_driver_sql(f"SELECT draw_id FROM {t}").scalar_one() is None
            assert f"ix_{t}_draw_id" in {i["name"] for i in sa.inspect(c).get_indexes(t)}
    with eng.begin() as c:
        with Operations.context(MigrationContext.configure(c)):
            mig.downgrade()
        for t in tables:
            assert "draw_id" not in {col["name"] for col in sa.inspect(c).get_columns(t)}
            assert c.exec_driver_sql(f"SELECT gacha_set_id FROM {t}").scalar_one() == 7
