"""「人」の層（D1）・Discord を配信者と人の側へ（D3）。利用者 2026-11-21 20:03。"""
from sqlalchemy import select

from app.models.listener import Listener
from app.models.target import Target


async def test_create_makes_listener_and_join_reuses(client, test_user_token, db_session):
    h = {"Authorization": f"Bearer {test_user_token}"}
    p1 = (await client.post("/api/projects", json={"name": "8月"}, headers=h)).json()["id"]
    p2 = (await client.post("/api/projects", json={"name": "9月"}, headers=h)).json()["id"]
    a = (await client.post(f"/api/projects/{p1}/targets", json={"name": "ゆき"}, headers=h)).json()
    assert a["listener_id"]
    # 別のプロジェクトで同じ名前を足すと、新しい人は作らず共通の名簿の人の参加になる（2026-11-22、配信者全体で比べる）
    r = await client.post(f"/api/projects/{p2}/targets", json={"name": "ゆき "}, headers=h)
    assert r.status_code == 201 and r.json()["listener_id"] == a["listener_id"]
    # 既にいる人を参加させる: 人は増えず、参加の記録（リンクは別）ができる
    b = (await client.post(f"/api/projects/{p2}/targets", json={"name": "ゆき", "listener_id": a["listener_id"]}, headers=h)).json()
    assert b["listener_id"] == a["listener_id"] and b["dl_token"] != a["dl_token"] and b["project_id"] == p2
    again = (await client.post(f"/api/projects/{p2}/targets", json={"name": "ゆき", "listener_id": a["listener_id"]}, headers=h)).json()
    assert again["id"] == b["id"]
    n = len((await db_session.scalars(select(Listener).where(Listener.name == "ゆき"))).all())
    assert n == 1


async def test_other_owner_listener_rejected(client, test_user_token, test_other_user_token):
    h = {"Authorization": f"Bearer {test_user_token}"}
    h2 = {"Authorization": f"Bearer {test_other_user_token}"}
    p1 = (await client.post("/api/projects", json={"name": "A"}, headers=h)).json()["id"]
    p2 = (await client.post("/api/projects", json={"name": "B"}, headers=h2)).json()["id"]
    a = (await client.post(f"/api/projects/{p1}/targets", json={"name": "そら"}, headers=h)).json()
    r = await client.post(f"/api/projects/{p2}/targets", json={"name": "そら", "listener_id": a["listener_id"]}, headers=h2)
    assert r.status_code == 404
    # 別の配信者なら同じ名前で作れる
    assert (await client.post(f"/api/projects/{p2}/targets", json={"name": "そら"}, headers=h2)).status_code == 201


async def test_archive_frees_name_and_rename_follows_person(client, test_user_token, db_session):
    h = {"Authorization": f"Bearer {test_user_token}"}
    p1 = (await client.post("/api/projects", json={"name": "A"}, headers=h)).json()["id"]
    p2 = (await client.post("/api/projects", json={"name": "B"}, headers=h)).json()["id"]
    a = (await client.post(f"/api/projects/{p1}/targets", json={"name": "あお"}, headers=h)).json()
    b = (await client.post(f"/api/projects/{p2}/targets", json={"name": "あお", "listener_id": a["listener_id"]}, headers=h)).json()
    # 名前を変えると人の名前が変わり、他のプロジェクトの参加もそろう
    assert (await client.patch(f"/api/projects/{p1}/targets/{a['id']}", json={"name": "あおい"}, headers=h)).status_code == 200
    tb = await db_session.get(Target, b["id"])
    await db_session.refresh(tb)
    assert tb.name == "あおい"
    # 片方だけアーカイブしても人は残る（同じ名前で足すと、その人がまた参加する）
    await client.delete(f"/api/projects/{p1}/targets/{a['id']}", headers=h)
    again = await client.post(f"/api/projects/{p1}/targets", json={"name": "あおい"}, headers=h)
    assert again.status_code == 201 and again.json()["listener_id"] == a["listener_id"] and again.json()["id"] != a["id"]
    # 最後の参加をアーカイブすると人もアーカイブされ、名前が空く（新しい人になる）
    await client.delete(f"/api/projects/{p1}/targets/{again.json()['id']}", headers=h)
    await client.delete(f"/api/projects/{p2}/targets/{b['id']}", headers=h)
    fresh = await client.post(f"/api/projects/{p1}/targets", json={"name": "あおい"}, headers=h)
    assert fresh.status_code == 201 and fresh.json()["listener_id"] != a["listener_id"]


async def test_import_uses_shared_listener_by_name(client, test_user_token, db_session):
    h = {"Authorization": f"Bearer {test_user_token}"}
    p1 = (await client.post("/api/projects", json={"name": "A"}, headers=h)).json()["id"]
    await client.post(f"/api/projects/{p1}/targets", json={"name": "みるく"}, headers=h)
    doc = {"format": "gacha3-local", "version": 1, "with_text_prizes": True, "project": {"name": "端末"}, "tags": [],
           "listeners": [{"local_id": "l1", "name": "みるく"}],
           "gachas": [{"local_id": "g1", "name": "g", "draw_mode": "repeatable", "probability_mode": "weight", "pity_enabled": False, "prizes": []}],
           "draws": []}
    r = await client.post("/api/projects/import/local", json=doc, headers=h)
    assert r.status_code == 201, r.text
    rows = (await db_session.scalars(select(Listener).where(Listener.name == "みるく"))).all()
    assert len(rows) == 1  # 同じ名前の人は共通の名簿の人（2026-11-22）。新しく作らない


async def test_list_people_owner_only(client, test_user_token, test_other_user_token):
    h = {"Authorization": f"Bearer {test_user_token}"}
    p1 = (await client.post("/api/projects", json={"name": "A"}, headers=h)).json()["id"]
    p2 = (await client.post("/api/projects", json={"name": "B"}, headers=h)).json()["id"]
    a = (await client.post(f"/api/projects/{p1}/targets", json={"name": "ねこ"}, headers=h)).json()
    await client.post(f"/api/projects/{p2}/targets", json={"name": "ねこ", "listener_id": a["listener_id"]}, headers=h)
    items = (await client.get("/api/listeners", headers=h)).json()["items"]
    me = next(x for x in items if x["id"] == a["listener_id"])
    assert me["project_ids"] == sorted([p1, p2])
    other = (await client.get("/api/listeners", headers={"Authorization": f"Bearer {test_other_user_token}"})).json()["items"]
    assert all(x["id"] != a["listener_id"] for x in other)
