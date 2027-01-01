"""#701: 取り消した回を記録ごと書き出して取り込み、取り込んだ先で戻すと、元のイベントで戻した時と同じになる。

戻す時は最後の取り消しの記録（gacha_draw_logs の detail）から、外した配ポスの使用・交換待ちに戻した権利・
「まだ渡していない」に戻した持ち越しを読むので、書き出しに取り消した回ごとの印を持たせ、取り込みで取り消しの記録を作る。
印の無い前のファイルは今まで通り取り込める。
"""
from sqlalchemy import select

from app.models.distribution import DistributionBonusUse
from app.models.gacha import DeferredPityGrant, GachaDraw, GachaDrawLog, GachaPrize
from tests.test_export_draw_links_579 import _export, _haipos_event, _import
from tests.test_void_choice_delivery_573 import _choice_set, _chosen, _grants, no_rate_limit  # noqa: F401


async def _roundtrip(client, h, doc):
    r = await client.post("/api/projects/import", json={"document": doc, "include_participants": True, "include_records": True}, headers=h)
    assert r.status_code == 201, r.text
    new = r.json()["project_id"]
    nsid = (await client.get(f"/api/projects/{new}/gacha-sets", headers=h)).json()["items"][0]["id"]
    return new, nsid, f"/api/projects/{new}/gacha-sets/{nsid}"


async def _pity_draw(db_session, nsid):
    db_session.expire_all()
    return await db_session.scalar(select(GachaDraw.id).where(GachaDraw.gacha_set_id == nsid, GachaDraw.kind == "pity"))


async def _voided_haipos_doc(client, h, db_session):
    pid, sid = await _haipos_event(client, h)
    did = (await db_session.scalars(select(GachaDraw.id).where(GachaDraw.gacha_set_id == sid))).one()
    assert (await client.post(f"/api/projects/{pid}/draws/d{did}/void", headers=h)).status_code == 200
    return await _export(client, h, pid)


async def test_restore_imported_haipos_draw_uses_haipos_again(client, test_user_token, db_session):
    h = {"Authorization": f"Bearer {test_user_token}"}
    doc = await _voided_haipos_doc(client, h, db_session)
    assert doc["records"]["draws"][0]["void"]["haipos"] is True
    new, nsid, ntid, ndid = await _import(client, h, doc, db_session)
    assert (await client.post(f"/api/projects/{new}/draws/d{ndid}/restore", headers=h)).status_code == 200
    db_session.expire_all()
    uses = (await db_session.scalars(select(DistributionBonusUse).where(DistributionBonusUse.gacha_set_id == nsid))).all()
    assert [u.draw_id for u in uses] == [ndid]
    # 元のイベントと同じく、配ポスは使用済みに戻り 2 回目は断られる
    r = await client.post(f"/api/projects/{new}/gacha-sets/{nsid}/roll", json={"target_id": ntid, "count": 1, "haipos": True}, headers=h)
    assert r.status_code != 200, r.text


async def test_restore_imported_choice_delivery_grants_again(client, db_session, test_user_token, test_project, test_target):
    pid, tid = test_project.id, test_target.id
    base, h, ids = await _choice_set(client, test_user_token, pid, tid)
    _, pdraw0 = await _chosen(client, db_session, base, h, tid, ids["rare"]["id"])
    assert (await client.post(f"/api/projects/{pid}/draws/d{pdraw0}/void", headers=h)).status_code == 200
    new, nsid, nbase = await _roundtrip(client, h, await _export(client, h, pid))
    pdraw = await _pity_draw(db_session, nsid)
    assert [g["status"] for g in await _grants(client, nbase, h)] == ["pending"]
    assert (await client.post(f"/api/projects/{new}/draws/d{pdraw}/restore", headers=h)).status_code == 200
    assert [g["status"] for g in await _grants(client, nbase, h)] == ["granted"]
    # もう一度取り消すと、また交換待ちに戻る（つながりも付け直している）
    assert (await client.post(f"/api/projects/{new}/draws/d{pdraw}/void", headers=h)).status_code == 200
    assert [g["status"] for g in await _grants(client, nbase, h)] == ["pending"]


async def test_restore_imported_choice_refused_after_choosing_again(client, db_session, test_user_token, test_project, test_target):
    pid, tid = test_project.id, test_target.id
    base, h, ids = await _choice_set(client, test_user_token, pid, tid)
    _, pdraw0 = await _chosen(client, db_session, base, h, tid, ids["rare"]["id"])
    assert (await client.post(f"/api/projects/{pid}/draws/d{pdraw0}/void", headers=h)).status_code == 200
    new, nsid, nbase = await _roundtrip(client, h, await _export(client, h, pid))
    pdraw = await _pity_draw(db_session, nsid)
    ntid = (await client.get(f"/api/projects/{new}/targets", headers=h)).json()["items"][0]["id"]
    common = await db_session.scalar(select(GachaPrize.id).where(GachaPrize.gacha_set_id == nsid, GachaPrize.name == "ふつう"))
    # 取り込んだ先で、交換待ちに戻った権利で別の景品を選ぶと、元のイベントと同じく戻すを断る
    await _chosen(client, db_session, nbase, h, ntid, common)
    r = await client.post(f"/api/projects/{new}/draws/d{pdraw}/restore", headers=h)
    assert r.status_code == 409, r.text


async def test_restore_imported_deferred_delivery_grants_again(client, db_session, test_user_token, test_project, test_target):
    from tests.test_void_deferred_delivery_604 import _delivered
    pid, tid = test_project.id, test_target.id
    _, h, _, draw_id = await _delivered(client, db_session, test_user_token, pid, tid)
    assert (await client.post(f"/api/projects/{pid}/draws/d{draw_id}/void", headers=h)).status_code == 200
    new, nsid, _ = await _roundtrip(client, h, await _export(client, h, pid))
    pdraw = await _pity_draw(db_session, nsid)
    assert (await client.post(f"/api/projects/{new}/draws/d{pdraw}/restore", headers=h)).status_code == 200
    db_session.expire_all()
    rows = (await db_session.scalars(select(DeferredPityGrant).where(DeferredPityGrant.gacha_set_id == nsid))).all()
    assert [(g.status, g.granted_draw_id) for g in rows] == [("granted", pdraw)]


async def test_old_file_without_void_detail_imports_as_before(client, test_user_token, db_session):
    h = {"Authorization": f"Bearer {test_user_token}"}
    doc = await _voided_haipos_doc(client, h, db_session)
    for d in doc["records"]["draws"]:
        d.pop("void", None)
    new, nsid, _, ndid = await _import(client, h, doc, db_session)
    assert (await db_session.scalars(select(GachaDrawLog).where(GachaDrawLog.project_id == new))).all() == []
    assert (await client.post(f"/api/projects/{new}/draws/d{ndid}/restore", headers=h)).status_code == 200


async def test_void_detail_pointing_to_unknown_grant_is_rejected(client, db_session, test_user_token, test_project, test_target):
    pid, tid = test_project.id, test_target.id
    base, h, ids = await _choice_set(client, test_user_token, pid, tid)
    _, pdraw0 = await _chosen(client, db_session, base, h, tid, ids["rare"]["id"])
    assert (await client.post(f"/api/projects/{pid}/draws/d{pdraw0}/void", headers=h)).status_code == 200
    doc = await _export(client, h, pid)
    voided = [d for d in doc["records"]["draws"] if d.get("void")]
    assert len(voided) == 1
    voided[0]["void"]["reopened_choice_grants"] = ["999999"]
    r = await client.post("/api/projects/import", json={"document": doc, "include_participants": True, "include_records": True}, headers=h)
    assert r.status_code == 422, r.text
