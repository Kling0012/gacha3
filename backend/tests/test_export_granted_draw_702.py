"""#702: 記録ごとの書き出し・取り込みで、交換・持ち越しを渡した引きとのつながり（granted_draw_id, #573・#604）を保つ。

取り込んだイベントでも、元のイベントと同じく渡した引きを取り消せば交換待ち・持ち越しに戻る。
granted_draw_id の無い前のファイルは、今まで通りつながり無しで取り込める。
"""
from sqlalchemy import select

from app.models.gacha import DeferredPityGrant, GachaDraw, GachaPityGrant
from tests.test_void_choice_delivery_573 import _choice_set, _chosen, _grants, no_rate_limit  # noqa: F401


async def _export(client, h, pid):
    return (await client.get(f"/api/projects/{pid}/export?participants=true&records=true", headers=h)).json()


async def _import(client, h, doc):
    r = await client.post("/api/projects/import", json={"document": doc, "include_participants": True, "include_records": True}, headers=h)
    assert r.status_code == 201, r.text
    new = r.json()["project_id"]
    nsid = (await client.get(f"/api/projects/{new}/gacha-sets", headers=h)).json()["items"][0]["id"]
    return new, nsid, f"/api/projects/{new}/gacha-sets/{nsid}"


async def _pity_draw(db_session, nsid):
    db_session.expire_all()
    return await db_session.scalar(select(GachaDraw.id).where(GachaDraw.gacha_set_id == nsid, GachaDraw.kind == "pity"))


async def test_choice_grant_keeps_delivering_draw(client, db_session, test_user_token, test_project, test_target):
    pid, tid = test_project.id, test_target.id
    base, h, ids = await _choice_set(client, test_user_token, pid, tid)
    await _chosen(client, db_session, base, h, tid, ids["rare"]["id"])
    doc = await _export(client, h, pid)
    assert all(g["granted_draw_id"] is not None for g in doc["records"]["pity_grants"])
    new, nsid, nbase = await _import(client, h, doc)
    pdraw = await _pity_draw(db_session, nsid)
    assert (await db_session.scalars(select(GachaPityGrant.granted_draw_id).where(GachaPityGrant.gacha_set_id == nsid))).all() == [pdraw]
    assert (await client.post(f"/api/projects/{new}/draws/d{pdraw}/void", headers=h)).status_code == 200
    # 元のイベントと同じく、交換の権利が交換待ちに戻って選び直せる
    assert [g["status"] for g in await _grants(client, nbase, h)] == ["pending"]


async def test_deferred_grant_keeps_delivering_draw(client, db_session, test_user_token, test_project, test_target):
    from tests.test_void_deferred_delivery_604 import _delivered
    pid, tid = test_project.id, test_target.id
    _, h, _, _ = await _delivered(client, db_session, test_user_token, pid, tid)
    new, nsid, _ = await _import(client, h, await _export(client, h, pid))
    pdraw = await _pity_draw(db_session, nsid)
    assert (await client.post(f"/api/projects/{new}/draws/d{pdraw}/void", headers=h)).status_code == 200
    db_session.expire_all()
    assert (await db_session.scalars(select(DeferredPityGrant.status).where(DeferredPityGrant.gacha_set_id == nsid))).all() == ["pending"]


async def test_old_file_without_granted_draw_imports_as_before(client, db_session, test_user_token, test_project, test_target):
    pid, tid = test_project.id, test_target.id
    base, h, ids = await _choice_set(client, test_user_token, pid, tid)
    await _chosen(client, db_session, base, h, tid, ids["rare"]["id"])
    doc = await _export(client, h, pid)
    for g in doc["records"]["pity_grants"] + doc["records"]["deferred_pity_grants"]:
        g.pop("granted_draw_id", None)
    _, nsid, nbase = await _import(client, h, doc)
    assert [g["status"] for g in await _grants(client, nbase, h)] == ["granted"]
    db_session.expire_all()
    assert (await db_session.scalars(select(GachaPityGrant.granted_draw_id).where(GachaPityGrant.gacha_set_id == nsid))).all() == [None]


async def test_unknown_granted_draw_is_rejected(client, db_session, test_user_token, test_project, test_target):
    pid, tid = test_project.id, test_target.id
    base, h, ids = await _choice_set(client, test_user_token, pid, tid)
    await _chosen(client, db_session, base, h, tid, ids["rare"]["id"])
    doc = await _export(client, h, pid)
    doc["records"]["pity_grants"][0]["granted_draw_id"] = "999999"
    r = await client.post("/api/projects/import", json={"document": doc, "include_participants": True, "include_records": True}, headers=h)
    assert r.status_code == 422
