"""#578: まとめたメンバーの参加が同じイベントに 2 つ残っていても、記録ごとの書き出し・取り込みが 500 にならない。

取り込みでは同じ名前の人は 1 つの参加にまとまるので、配ポスの使用（ガチャ×参加で 1 行）と
持ち越した天井の景品（ガチャ×参加×景品で 1 行）は、重なりを 1 行にまとめて入れる。
"""
from sqlalchemy import select

from app.models.distribution import DistributionBonusUse
from app.models.gacha import DeferredPityGrant, GachaPrize


async def _event_with_merged_members(client, h, haipos=True):
    pid = (await client.post("/api/projects", json={"name": "p"}, headers=h)).json()["id"]
    sid = (await client.post(f"/api/projects/{pid}/gacha-sets", json={"name": "A", "draw_mode": "repeatable", "probability_mode": "weight", "free_roll_count": 2}, headers=h)).json()["id"]
    await client.patch(f"/api/projects/{pid}/gacha-sets/{sid}", json={"free_roll_count": 2}, headers=h)
    fid = (await client.post(f"/api/projects/{pid}/files/text", json={"label": "x", "content": "x"}, headers=h)).json()["id"]
    await client.post(f"/api/projects/{pid}/gacha-sets/{sid}/prizes", json={"name": "x", "weight": 1, "file_id": fid}, headers=h)
    await client.post(f"/api/projects/{pid}/gacha-sets/{sid}/activate", headers=h)
    a = (await client.post(f"/api/projects/{pid}/targets", json={"name": "そら"}, headers=h)).json()
    b = (await client.post(f"/api/projects/{pid}/targets", json={"name": "そら2"}, headers=h)).json()
    for t in (a, b):
        r = await client.post(f"/api/projects/{pid}/gacha-sets/{sid}/roll", json={"target_id": t["id"], "count": 1, "haipos": haipos}, headers=h)
        assert r.status_code == 200, r.text
    # 同じ人を 2 人で登録していたので、まとめる（同じイベントに同じ人の参加が 2 つ残る）
    r = await client.post(f"/api/listeners/{a['listener_id']}/merge", json={"other_id": b["listener_id"]}, headers=h)
    assert r.status_code == 200, r.text
    return pid, sid, a["id"], b["id"]


async def _import(client, h, pid):
    doc = (await client.get(f"/api/projects/{pid}/export?participants=true&records=true", headers=h)).json()
    r = await client.post("/api/projects/import", json={"document": doc, "include_participants": True, "include_records": True}, headers=h)
    assert r.status_code == 201, r.text
    new = r.json()["project_id"]
    nsid = (await client.get(f"/api/projects/{new}/gacha-sets", headers=h)).json()["items"][0]["id"]
    targets = (await client.get(f"/api/projects/{new}/targets", headers=h)).json()["items"]
    return nsid, targets


async def test_import_after_merge_with_haipos_keeps_one_bonus_use(client, test_user_token, db_session):
    h = {"Authorization": f"Bearer {test_user_token}"}
    pid, _, _, _ = await _event_with_merged_members(client, h)
    nsid, targets = await _import(client, h, pid)
    assert len(targets) == 1  # 同じ人は 1 つの参加にまとまる
    uses = (await db_session.scalars(select(DistributionBonusUse).where(DistributionBonusUse.gacha_set_id == nsid))).all()
    assert [u.target_id for u in uses] == [targets[0]["id"]]


async def test_import_after_merge_with_deferred_pity_keeps_one_per_prize(client, test_user_token, db_session):
    h = {"Authorization": f"Bearer {test_user_token}"}
    pid, sid, ta, tb = await _event_with_merged_members(client, h, haipos=False)
    prize_id = (await db_session.scalars(select(GachaPrize.id).where(GachaPrize.gacha_set_id == sid))).one()
    # 2 人とも在庫切れで同じ天井の景品を持ち越していた
    db_session.add_all([DeferredPityGrant(gacha_set_id=sid, target_id=ta, gacha_prize_id=prize_id, status="pending", attempts=1),
                        DeferredPityGrant(gacha_set_id=sid, target_id=tb, gacha_prize_id=prize_id, status="pending", attempts=2)])
    await db_session.commit()
    nsid, targets = await _import(client, h, pid)
    rows = (await db_session.scalars(select(DeferredPityGrant).where(DeferredPityGrant.gacha_set_id == nsid))).all()
    # 1 行にまとまり、書き出しの順で先の行（元の id の小さい方）を残す
    assert [(r.target_id, r.status, r.attempts) for r in rows] == [(targets[0]["id"], "pending", 1)]
