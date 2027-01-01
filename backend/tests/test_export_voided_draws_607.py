"""#607: 記録ごとの書き出し・取り込みで、取り消した回は取り消した回のまま（印と中身つき）持って行く（案 A、持ち主の決定）。
取り込んだ先でも「取り消しも出す」で見え、戻せる。印の無い前のファイルは今まで通り取り込める。"""
from sqlalchemy import select

from app.models.gacha import GachaDraw


async def _event(client, h):
    pid = (await client.post("/api/projects", json={"name": "元"}, headers=h)).json()["id"]
    sid = (await client.post(f"/api/projects/{pid}/gacha-sets", json={"name": "A", "draw_mode": "repeatable", "probability_mode": "weight"}, headers=h)).json()["id"]
    fid = (await client.post(f"/api/projects/{pid}/files/text", json={"label": "x", "content": "x"}, headers=h)).json()["id"]
    await client.post(f"/api/projects/{pid}/gacha-sets/{sid}/prizes", json={"name": "x", "weight": 1, "file_id": fid}, headers=h)
    assert (await client.post(f"/api/projects/{pid}/gacha-sets/{sid}/activate", headers=h)).status_code == 200
    t = (await client.post(f"/api/projects/{pid}/targets", json={"name": "そら"}, headers=h)).json()
    r = await client.post(f"/api/projects/{pid}/gacha-sets/{sid}/roll", json={"target_id": t["id"], "count": 3}, headers=h)
    assert r.status_code == 200, r.text
    return pid, sid


async def _voided_event(client, h, db_session):
    pid, sid = await _event(client, h)
    draw_id = (await db_session.scalars(select(GachaDraw.id).where(GachaDraw.gacha_set_id == sid))).one()
    assert (await client.post(f"/api/projects/{pid}/draws/d{draw_id}/void", headers=h)).status_code == 200
    doc = (await client.get(f"/api/projects/{pid}/export?participants=true&records=true", headers=h)).json()
    return pid, doc


async def _import(client, h, doc):
    r = await client.post("/api/projects/import", json={"document": doc, "include_participants": True, "include_records": True}, headers=h)
    assert r.status_code == 201, r.text
    return r.json()["project_id"]


async def _history(client, h, pid, include_voided):
    q = "?include_voided=true" if include_voided else ""
    return (await client.get(f"/api/projects/{pid}/gacha-history/draws{q}", headers=h)).json()["items"]


async def test_export_keeps_void_mark_and_rolls(client, test_user_token, db_session):
    h = {"Authorization": f"Bearer {test_user_token}"}
    _, doc = await _voided_event(client, h, db_session)
    draws, rolls = doc["records"]["draws"], doc["records"]["rolls"]
    assert len(draws) == 1 and draws[0]["voided_at"]
    assert len(rolls) == 3 and {r["draw_id"] for r in rolls} == {draws[0]["id"]}


async def test_imported_voided_draw_shows_and_can_be_restored(client, test_user_token, db_session):
    h = {"Authorization": f"Bearer {test_user_token}"}
    _, doc = await _voided_event(client, h, db_session)
    new = await _import(client, h, doc)
    assert await _history(client, h, new, False) == []  # 取り消した回は集計側には出ない
    items = await _history(client, h, new, True)
    assert len(items) == 1 and items[0]["voided"] is True and items[0]["rolls"] == 3
    assert (await client.post(f"/api/projects/{new}/draws/{items[0]['draw_ref']}/restore", headers=h)).status_code == 200
    items = await _history(client, h, new, False)
    assert len(items) == 1 and items[0]["voided"] is False and items[0]["rolls"] == 3


async def test_live_draw_round_trip_unchanged(client, test_user_token):
    h = {"Authorization": f"Bearer {test_user_token}"}
    pid, _ = await _event(client, h)
    doc = (await client.get(f"/api/projects/{pid}/export?participants=true&records=true", headers=h)).json()
    assert doc["records"]["draws"][0]["voided_at"] is None and len(doc["records"]["rolls"]) == 3
    items = await _history(client, h, await _import(client, h, doc), True)
    assert len(items) == 1 and items[0]["voided"] is False and items[0]["rolls"] == 3


async def test_old_file_without_void_mark_imports_as_before(client, test_user_token, db_session):
    h = {"Authorization": f"Bearer {test_user_token}"}
    _, doc = await _voided_event(client, h, db_session)
    # 前の書き出し: 引きに印が無く、取り消した回の中身も無い
    for d in doc["records"]["draws"]:
        d.pop("voided_at", None)
    doc["records"]["rolls"] = []
    new = await _import(client, h, doc)
    sid = (await client.get(f"/api/projects/{new}/gacha-sets", headers=h)).json()["items"][0]["id"]
    rows = (await db_session.scalars(select(GachaDraw).where(GachaDraw.gacha_set_id == sid))).all()
    assert len(rows) == 1 and rows[0].voided_at is None
