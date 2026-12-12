"""#579: 記録ごとの書き出し・取り込みで、配ポスの使用・天井の権利（交換待ち・持ち越し）と引きのつながりを保つ。

取り込んだイベントでも、元のイベントと同じく引きを取り消せば配ポスがまた使え、交換待ちも消える（#445）。
前に書き出した draw_id の無いファイルは、今まで通りつながり無しで取り込める。
"""
from sqlalchemy import select

from app.models.distribution import DistributionBonusUse
from app.models.gacha import DeferredPityGrant, GachaDraw, GachaPityGrant, GachaPrize
from tests.test_p0_integration import _setup


async def _haipos_event(client, h):
    pid = (await client.post("/api/projects", json={"name": "元"}, headers=h)).json()["id"]
    sid = (await client.post(f"/api/projects/{pid}/gacha-sets", json={"name": "A", "draw_mode": "repeatable", "probability_mode": "weight", "free_roll_count": 2}, headers=h)).json()["id"]
    await client.patch(f"/api/projects/{pid}/gacha-sets/{sid}", json={"free_roll_count": 2}, headers=h)
    fid = (await client.post(f"/api/projects/{pid}/files/text", json={"label": "x", "content": "x"}, headers=h)).json()["id"]
    await client.post(f"/api/projects/{pid}/gacha-sets/{sid}/prizes", json={"name": "x", "weight": 1, "file_id": fid}, headers=h)
    await client.post(f"/api/projects/{pid}/gacha-sets/{sid}/activate", headers=h)
    t = (await client.post(f"/api/projects/{pid}/targets", json={"name": "そら"}, headers=h)).json()
    r = await client.post(f"/api/projects/{pid}/gacha-sets/{sid}/roll", json={"target_id": t["id"], "count": 1, "haipos": True}, headers=h)
    assert r.status_code == 200, r.text
    return pid, sid


async def _export(client, h, pid):
    return (await client.get(f"/api/projects/{pid}/export?participants=true&records=true", headers=h)).json()


async def _import(client, h, doc, db_session):
    r = await client.post("/api/projects/import", json={"document": doc, "include_participants": True, "include_records": True}, headers=h)
    assert r.status_code == 201, r.text
    new = r.json()["project_id"]
    nsid = (await client.get(f"/api/projects/{new}/gacha-sets", headers=h)).json()["items"][0]["id"]
    ntid = (await client.get(f"/api/projects/{new}/targets", headers=h)).json()["items"][0]["id"]
    draw_id = (await db_session.scalars(select(GachaDraw.id).where(GachaDraw.gacha_set_id == nsid))).one()
    return new, nsid, ntid, draw_id


async def test_imported_event_frees_haipos_on_void(client, test_user_token, db_session):
    h = {"Authorization": f"Bearer {test_user_token}"}
    pid, _ = await _haipos_event(client, h)
    new, nsid, ntid, draw_id = await _import(client, h, await _export(client, h, pid), db_session)
    use = (await db_session.scalars(select(DistributionBonusUse).where(DistributionBonusUse.gacha_set_id == nsid))).one()
    assert use.draw_id == draw_id
    assert (await client.post(f"/api/projects/{new}/draws/d{draw_id}/void", headers=h)).status_code == 200
    # 取り込んだ先でも、配ポスを使った引きを取り消したら配ポスはまた使える
    r = await client.post(f"/api/projects/{new}/gacha-sets/{nsid}/roll", json={"target_id": ntid, "count": 1, "haipos": True}, headers=h)
    assert r.status_code == 200, r.text


def _choice_rule(n, ssr, common, rare):
    return [{"index": 0, "type": "every_n", "every_n": 1, "quantity": 1, "reward": "choice"}]


async def _pending(db_session, sid):
    db_session.expire_all()
    return len((await db_session.scalars(select(GachaPityGrant).where(GachaPityGrant.gacha_set_id == sid, GachaPityGrant.status == "pending"))).all())


async def test_imported_event_voids_choice_grant_on_void(client, test_user_token, test_project, db_session):
    pid = test_project.id
    base, h, _ = await _setup(client, test_user_token, pid, rules=_choice_rule)
    t = (await client.post(f"/api/projects/{pid}/targets", json={"name": "ゆき"}, headers=h)).json()
    assert (await client.post(f"{base}/roll", json={"target_id": t["id"], "count": 1}, headers=h)).status_code == 200
    new, nsid, _, draw_id = await _import(client, h, await _export(client, h, pid), db_session)
    assert await _pending(db_session, nsid) == 1
    assert (await client.post(f"/api/projects/{new}/draws/d{draw_id}/void", headers=h)).status_code == 200
    # 元のイベントと同じく、権利を作った引きを取り消したら「交換待ち」も消える（#445）
    assert await _pending(db_session, nsid) == 0


async def test_deferred_pity_grant_keeps_draw_link(client, test_user_token, db_session):
    h = {"Authorization": f"Bearer {test_user_token}"}
    pid, sid = await _haipos_event(client, h)
    src_draw = (await db_session.scalars(select(GachaDraw.id).where(GachaDraw.gacha_set_id == sid))).one()
    prize_id = (await db_session.scalars(select(GachaPrize.id).where(GachaPrize.gacha_set_id == sid))).one()
    tid = (await db_session.scalars(select(GachaDraw.target_id).where(GachaDraw.id == src_draw))).one()
    # 在庫切れで持ち越した天井の景品（この引きで作られた）
    db_session.add(DeferredPityGrant(gacha_set_id=sid, target_id=tid, gacha_prize_id=prize_id, status="pending", draw_id=src_draw))
    await db_session.commit()
    new, nsid, _, draw_id = await _import(client, h, await _export(client, h, pid), db_session)
    row = (await db_session.scalars(select(DeferredPityGrant).where(DeferredPityGrant.gacha_set_id == nsid))).one()
    row_id = row.id
    assert row.draw_id == draw_id
    assert (await client.post(f"/api/projects/{new}/draws/d{draw_id}/void", headers=h)).status_code == 200
    db_session.expire_all()
    assert (await db_session.get(DeferredPityGrant, row_id)).status == "voided"


async def test_old_export_without_draw_links_still_imports(client, test_user_token, db_session):
    h = {"Authorization": f"Bearer {test_user_token}"}
    pid, _ = await _haipos_event(client, h)
    doc = await _export(client, h, pid)
    for key in ("pity_grants", "deferred_pity_grants", "bonus_uses"):
        for row in doc["records"][key]:
            row.pop("draw_id", None)
    _, nsid, _, _ = await _import(client, h, doc, db_session)
    use = (await db_session.scalars(select(DistributionBonusUse).where(DistributionBonusUse.gacha_set_id == nsid))).one()
    assert use.draw_id is None


async def test_import_rejects_link_to_missing_draw(client, test_user_token):
    h = {"Authorization": f"Bearer {test_user_token}"}
    pid, _ = await _haipos_event(client, h)
    doc = await _export(client, h, pid)
    doc["records"]["bonus_uses"][0]["draw_id"] = "999999"
    r = await client.post("/api/projects/import", json={"document": doc, "include_participants": True, "include_records": True}, headers=h)
    assert r.status_code == 422, r.text
