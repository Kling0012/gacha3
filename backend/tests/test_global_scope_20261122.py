"""全体（配信者の持ち物）とプロジェクト（企画）の切り分け（利用者 2026-11-22 16:03）。

全体: リスナー（人）・景品ファイル。プロジェクト: 参加者・ガチャ・レアリティ・記録。
"""
from sqlalchemy import select

from app.models.file import File
from app.models.listener import Listener
from app.models.target import Target


def H(tok):
    return {"Authorization": f"Bearer {tok}"}


async def _text(client, h, pid=None, label="景品A"):
    url = f"/api/projects/{pid}/files/text" if pid else "/api/files/text"
    r = await client.post(url, json={"label": label, "content": "https://example.com/a"}, headers=h)
    assert r.status_code == 201, r.text
    return r.json()


async def test_one_file_used_by_gachas_of_two_projects(client, test_user_token):
    h = H(test_user_token)
    p1 = (await client.post("/api/projects", json={"name": "A"}, headers=h)).json()["id"]
    p2 = (await client.post("/api/projects", json={"name": "B"}, headers=h)).json()["id"]
    f = await _text(client, h, p1)
    assert f["owner_id"] and f["project_id"] == p1
    # B のファイル一覧（景品ライブラリ）にも出る
    items = (await client.get(f"/api/projects/{p2}/files", headers=h)).json()["items"]
    assert [i["id"] for i in items] == [f["id"]]
    for pid in (p1, p2):
        s = (await client.post(f"/api/projects/{pid}/gacha-sets", json={"name": "g"}, headers=h)).json()
        r = await client.post(f"/api/projects/{pid}/gacha-sets/{s['id']}/prizes", json={"file_id": f["id"], "weight": 1}, headers=h)
        assert r.status_code in (200, 201), r.text


async def test_library_endpoints_and_other_owner_blocked(client, test_user_token, test_other_user_token):
    h, h2 = H(test_user_token), H(test_other_user_token)
    f = await _text(client, h, None, "ライブラリ直")
    assert f["project_id"] is None
    lib = (await client.get("/api/files", headers=h)).json()
    assert lib["total"] == 1 and lib["summary"]["text_entry_count"] == 1
    assert (await client.get("/api/files", headers=h2)).json()["total"] == 0
    # 別の配信者のプロジェクトのガチャには入らない
    p = (await client.post("/api/projects", json={"name": "他"}, headers=h2)).json()["id"]
    s = (await client.post(f"/api/projects/{p}/gacha-sets", json={"name": "g"}, headers=h2)).json()
    r = await client.post(f"/api/projects/{p}/gacha-sets/{s['id']}/prizes", json={"file_id": f["id"], "weight": 1}, headers=h2)
    assert r.status_code == 400
    assert (await client.patch(f"/api/files/{f['id']}", json={"original_name": "x"}, headers=h2)).status_code == 404
    assert (await client.patch(f"/api/files/{f['id']}/stock", json={"stock_quantity": 3}, headers=h)).json()["stock_quantity"] == 3
    assert (await client.delete(f"/api/files/{f['id']}", headers=h2)).status_code == 404
    assert (await client.delete(f"/api/files/{f['id']}", headers=h)).status_code == 204


async def test_delete_project_keeps_files_and_listeners(client, test_user_token, db_session):
    h = H(test_user_token)
    p1 = (await client.post("/api/projects", json={"name": "A"}, headers=h)).json()["id"]
    p2 = (await client.post("/api/projects", json={"name": "B"}, headers=h)).json()["id"]
    f = await _text(client, h, p1)
    t = (await client.post(f"/api/projects/{p1}/targets", json={"name": "ゆず"}, headers=h)).json()
    s = (await client.post(f"/api/projects/{p2}/gacha-sets", json={"name": "g"}, headers=h)).json()
    await client.post(f"/api/projects/{p2}/gacha-sets/{s['id']}/prizes", json={"file_id": f["id"], "weight": 1}, headers=h)
    assert (await client.delete(f"/api/projects/{p1}", headers=h)).status_code == 204
    db_session.expire_all()
    left = await db_session.get(File, f["id"])
    assert left is not None and left.project_id is None
    lis = await db_session.get(Listener, t["listener_id"])
    assert lis is not None and not lis.is_archived
    assert (await db_session.scalars(select(Target).where(Target.project_id == p1))).all() == []
    # 残った景品は B のガチャでそのまま使え、ライブラリにも出る
    assert [i["id"] for i in (await client.get("/api/files", headers=h)).json()["items"]] == [f["id"]]
    # 人も名簿に残り、別のプロジェクトに同じ名前で足すとその人の参加になる
    again = (await client.post(f"/api/projects/{p2}/targets", json={"name": "ゆず"}, headers=h)).json()
    assert again["listener_id"] == t["listener_id"]


async def test_import_into_project_reuses_participant(client, test_user_token, db_session):
    h = H(test_user_token)
    p1 = (await client.post("/api/projects", json={"name": "A"}, headers=h)).json()["id"]
    t = (await client.post(f"/api/projects/{p1}/targets", json={"name": "みかん"}, headers=h)).json()
    f = await _text(client, h, p1)
    r = await client.post(f"/api/projects/{p1}/import/local", json={"format": "gacha3-local", "version": 1, "listeners": [{"name": "みかん"}, {"name": "りんご"}],
                                "gachas": [{"name": "g", "draw_mode": "repeatable", "probability_mode": "weight", "pity_enabled": False,
                                            "prizes": [{"file_id": f["id"], "name": "A", "weight": 1, "is_lose": False}]}]}, headers=h)
    assert r.status_code in (200, 201), r.text
    rows = (await db_session.scalars(select(Target).where(Target.project_id == p1, Target.is_archived.is_(False)))).all()
    assert sorted(x.name for x in rows) == ["みかん", "りんご"]
    assert [x.listener_id for x in rows if x.name == "みかん"] == [t["listener_id"]]



async def test_add_listener_from_listener_page(client, test_user_token, test_other_user_token, db_session):
    h = H(test_user_token)
    r = await client.post("/api/listeners", json={"name": "ほのか"}, headers=h)
    assert r.status_code == 201, r.text
    p = r.json()
    assert p["project_ids"] == [] and p["discord_channel_id"] is None
    assert (await db_session.scalars(select(Target).where(Target.listener_id == p["id"]))).all() == []
    items = (await client.get("/api/listeners", headers=h)).json()["items"]
    assert [x["name"] for x in items] == ["ほのか"]
    # 空白・全角半角だけ違う名前も同じ名前として止める
    r = await client.post("/api/listeners", json={"name": "ほのか "}, headers=h)
    assert r.status_code == 400 and "ほのか" in r.json()["detail"]
    assert (await client.post("/api/listeners", json={"name": "  "}, headers=h)).status_code == 422
    # 別の配信者には関係ない
    assert (await client.post("/api/listeners", json={"name": "ほのか"}, headers=H(test_other_user_token))).status_code == 201
    # 足した人をプロジェクトの参加者にできる
    pid = (await client.post("/api/projects", json={"name": "A"}, headers=h)).json()["id"]
    t = (await client.post(f"/api/projects/{pid}/targets", json={"name": "ほのか"}, headers=h)).json()
    assert t["listener_id"] == p["id"]
