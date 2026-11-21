"""公開プロジェクトのページ（D8）。"""


async def _setup(client, h, is_public):
    pid = (await client.post("/api/projects", json={"name": "公開", "description": "説明です", "is_public": is_public}, headers=h)).json()["id"]
    sid = (await client.post(f"/api/projects/{pid}/gacha-sets", json={"name": "通常", "description": "ガチャの説明", "draw_mode": "repeatable", "probability_mode": "weight"}, headers=h)).json()["id"]
    await client.post(f"/api/projects/{pid}/gacha-sets/{sid}/prizes", json={"name": "はずれ", "weight": 1, "is_lose": True}, headers=h)
    await client.post(f"/api/projects/{pid}/gacha-sets/{sid}/activate", headers=h)
    draft = (await client.post(f"/api/projects/{pid}/gacha-sets", json={"name": "下書き", "draw_mode": "repeatable", "probability_mode": "weight"}, headers=h)).json()["id"]
    t = (await client.post(f"/api/projects/{pid}/targets", json={"name": "きのこ"}, headers=h)).json()
    await client.post(f"/api/projects/{pid}/gacha-sets/{sid}/roll", json={"target_id": t["id"], "count": 2}, headers=h)
    return pid, sid, draft, t


async def test_public_page_without_login(client, test_user_token):
    h = {"Authorization": f"Bearer {test_user_token}"}
    pid, sid, draft, t = await _setup(client, h, True)
    await client.delete(f"/api/projects/{pid}/targets/{t['id']}", headers=h)
    client.cookies.clear()
    r = await client.get(f"/api/public/projects/{pid}")
    assert r.status_code == 200, r.text
    j = r.json()
    assert j["description"] == "説明です"
    assert [s["name"] for s in j["sets"]] == ["通常"]  # 下書きは出さない
    assert j["sets"][0]["description"] == "ガチャの説明" and j["sets"][0]["roll_count"] == 2
    hj = (await client.get(f"/api/public/projects/{pid}/history")).json()
    assert hj["total"] == 2 and hj["items"][0]["target_name"] == "きのこ"
    assert (await client.get(f"/api/public/projects/{pid}/history?gacha_set_id={draft}")).json()["total"] == 0


async def test_private_project_is_404(client, test_user_token):
    h = {"Authorization": f"Bearer {test_user_token}"}
    pid, *_ = await _setup(client, h, False)
    assert (await client.get(f"/api/public/projects/{pid}")).status_code == 404
    assert (await client.get(f"/api/public/projects/{pid}/history")).status_code == 404
    assert (await client.get("/api/public/projects/999999")).status_code == 404


async def test_description_and_name_editable_after_rolls(client, test_user_token):
    h = {"Authorization": f"Bearer {test_user_token}"}
    pid, sid, *_ = await _setup(client, h, True)
    r = await client.patch(f"/api/projects/{pid}/gacha-sets/{sid}", json={"description": "あとから書いた", "name": "改名"}, headers=h)
    assert r.status_code == 200, r.text
    j = (await client.get(f"/api/public/projects/{pid}")).json()
    assert j["sets"][0]["name"] == "改名" and j["sets"][0]["description"] == "あとから書いた"
    # 抽選に関わる項目は今まで通り止める
    assert (await client.patch(f"/api/projects/{pid}/gacha-sets/{sid}", json={"draw_mode": "exhaustible_set"}, headers=h)).status_code == 400
