"""ガチャ・企画を「終える」（D9）。"""


async def _set(client, h, pid, name="通常"):
    sid = (await client.post(f"/api/projects/{pid}/gacha-sets", json={"name": name, "draw_mode": "repeatable", "probability_mode": "weight"}, headers=h)).json()["id"]
    await client.post(f"/api/projects/{pid}/gacha-sets/{sid}/prizes", json={"name": "はずれ", "weight": 1, "is_lose": True}, headers=h)
    await client.post(f"/api/projects/{pid}/gacha-sets/{sid}/activate", headers=h)
    return sid


async def test_finish_project_ends_all_sets_and_keeps_links(client, test_user_token):
    h = {"Authorization": f"Bearer {test_user_token}"}
    pid = (await client.post("/api/projects", json={"name": "企画"}, headers=h)).json()["id"]
    a, b = await _set(client, h, pid, "A"), await _set(client, h, pid, "B")
    t = (await client.post(f"/api/projects/{pid}/targets", json={"name": "あおい"}, headers=h)).json()
    assert (await client.post(f"/api/projects/{pid}/gacha-sets/{a}/roll", json={"target_id": t["id"], "count": 1}, headers=h)).status_code == 200
    r = await client.post(f"/api/projects/{pid}/finish", headers=h)
    assert r.status_code == 200, r.text
    assert r.json()["finished"] == 2
    for sid in (a, b):
        assert (await client.get(f"/api/projects/{pid}/gacha-sets/{sid}", headers=h)).json()["status"] == "distributed"
    assert (await client.post(f"/api/projects/{pid}/gacha-sets/{a}/roll", json={"target_id": t["id"], "count": 1}, headers=h)).status_code == 400
    # 受け取りリンクはそのまま開ける
    tok = t["dl_token"]
    assert (await client.get(f"/api/download/{tok}/info")).status_code == 200
    # 一覧は既定では終えた物を除き、include_distributed で全部
    assert (await client.get(f"/api/projects/{pid}/gacha-sets", headers=h)).json()["items"] == []
    assert len((await client.get(f"/api/projects/{pid}/gacha-sets?include_distributed=true", headers=h)).json()["items"]) == 2
    # 1 つだけ戻せる
    assert (await client.post(f"/api/projects/{pid}/gacha-sets/{b}/activate", headers=h)).status_code == 200
    assert (await client.post(f"/api/projects/{pid}/finish", headers=h)).json()["finished"] == 1


async def test_cannot_end_other_projects_set(client, test_user_token):
    h = {"Authorization": f"Bearer {test_user_token}"}
    p1 = (await client.post("/api/projects", json={"name": "P1"}, headers=h)).json()["id"]
    p2 = (await client.post("/api/projects", json={"name": "P2"}, headers=h)).json()["id"]
    s2 = await _set(client, h, p2)
    assert (await client.post(f"/api/projects/{p1}/gacha-sets/{s2}/archive", headers=h)).status_code == 404
    assert (await client.get(f"/api/projects/{p2}/gacha-sets/{s2}", headers=h)).json()["status"] == "active"
