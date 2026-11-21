"""リスナーの画面（人の一覧・詳細・まとめる・アーカイブ）と人ごとの受け取りリンク（D2）。"""


async def _two_projects(client, h):
    p1 = (await client.post("/api/projects", json={"name": "8月"}, headers=h)).json()["id"]
    p2 = (await client.post("/api/projects", json={"name": "9月"}, headers=h)).json()["id"]
    return p1, p2


async def test_detail_lists_participations_and_pt(client, test_user_token):
    h = {"Authorization": f"Bearer {test_user_token}"}
    p1, p2 = await _two_projects(client, h)
    a = (await client.post(f"/api/projects/{p1}/targets", json={"name": "ゆき"}, headers=h)).json()
    b = (await client.post(f"/api/projects/{p2}/targets", json={"name": "ゆき", "listener_id": a["listener_id"]}, headers=h)).json()
    d = (await client.get(f"/api/listeners/{a['listener_id']}", headers=h)).json()
    assert {x["project_name"] for x in d["participations"]} == {"8月", "9月"} and d["dl_url"].startswith("/dl/all/")
    assert {x["target_id"] for x in d["participations"]} == {a["id"], b["id"]}
    items = (await client.get("/api/listeners", headers=h)).json()["items"]
    assert next(x for x in items if x["id"] == a["listener_id"])["total_pt_spent"] == 0


async def test_person_link_shows_active_links_only(client, test_user_token):
    h = {"Authorization": f"Bearer {test_user_token}"}
    p1, p2 = await _two_projects(client, h)
    a = (await client.post(f"/api/projects/{p1}/targets", json={"name": "そら"}, headers=h)).json()
    b = (await client.post(f"/api/projects/{p2}/targets", json={"name": "そら", "listener_id": a["listener_id"]}, headers=h)).json()
    tok = (await client.get(f"/api/listeners/{a['listener_id']}", headers=h)).json()["dl_url"].split("/dl/all/")[1]
    r = (await client.get(f"/api/dl-all/{tok}")).json()  # ログイン不要
    assert sorted(x["dl_url"] for x in r["links"]) == sorted([f"/dl/{a['dl_token']}", f"/dl/{b['dl_token']}"])
    await client.delete(f"/api/projects/{p1}/targets/{a['id']}", headers=h)  # 片方のリンクを止める
    r = (await client.get(f"/api/dl-all/{tok}")).json()
    assert [x["dl_url"] for x in r["links"]] == [f"/dl/{b['dl_token']}"]
    assert (await client.get("/api/dl-all/nope")).status_code == 404


async def test_merge_only_when_chosen_keeps_links(client, test_user_token, test_other_user_token):
    h = {"Authorization": f"Bearer {test_user_token}"}
    p1, p2 = await _two_projects(client, h)
    a = (await client.post(f"/api/projects/{p1}/targets", json={"name": "ゆき"}, headers=h)).json()
    b = (await client.post(f"/api/projects/{p2}/targets", json={"name": "ゆきち"}, headers=h)).json()
    assert a["listener_id"] != b["listener_id"]
    # 他人の人はまとめられない
    assert (await client.post(f"/api/listeners/{a['listener_id']}/merge", json={"other_id": b["listener_id"]},
                              headers={"Authorization": f"Bearer {test_other_user_token}"})).status_code == 404
    r = await client.post(f"/api/listeners/{a['listener_id']}/merge", json={"other_id": b["listener_id"]}, headers=h)
    assert r.status_code == 200
    d = (await client.get(f"/api/listeners/{a['listener_id']}", headers=h)).json()
    assert {x["target_id"] for x in d["participations"]} == {a["id"], b["id"]}
    ts = (await client.get(f"/api/projects/{p2}/targets", headers=h)).json()["items"]
    assert ts[0]["dl_token"] == b["dl_token"]  # リンクは変わらない
    items = (await client.get("/api/listeners", headers=h)).json()["items"]
    assert all(x["id"] != b["listener_id"] for x in items)  # まとめた側はアーカイブ


async def test_rename_archive_restore(client, test_user_token):
    h = {"Authorization": f"Bearer {test_user_token}"}
    p1, _ = await _two_projects(client, h)
    a = (await client.post(f"/api/projects/{p1}/targets", json={"name": "あお"}, headers=h)).json()
    lid = a["listener_id"]
    assert (await client.patch(f"/api/listeners/{lid}", json={"name": "あおい"}, headers=h)).status_code == 200
    ts = (await client.get(f"/api/projects/{p1}/targets", headers=h)).json()["items"]
    assert ts[0]["name"] == "あおい"
    assert (await client.post(f"/api/listeners/{lid}/archive", headers=h)).status_code == 200
    assert all(x["id"] != lid for x in (await client.get("/api/listeners", headers=h)).json()["items"])
    # 名前が空くので同じ名前の新しい人が作れる。そのあと戻そうとすると同名で止まる
    new = await client.post(f"/api/projects/{p1}/targets", json={"name": "あおい "}, headers=h)
    assert new.status_code == 201
    assert (await client.post(f"/api/listeners/{lid}/restore", headers=h)).status_code == 400
    await client.patch(f"/api/listeners/{new.json()['listener_id']}", json={"name": "べつ"}, headers=h)
    assert (await client.post(f"/api/listeners/{lid}/restore", headers=h)).status_code == 200
