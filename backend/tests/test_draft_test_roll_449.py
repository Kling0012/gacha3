"""下書きのガチャでテストで引いても公開にならない（#449）。"""


async def _draft_set(client, h):
    pid = (await client.post("/api/projects", json={"name": "下書きの試し"}, headers=h)).json()["id"]
    s = (await client.post(f"/api/projects/{pid}/gacha-sets", json={"name": "下書き"}, headers=h)).json()
    base = f"/api/projects/{pid}/gacha-sets/{s['id']}"
    fid = (await client.post(f"/api/projects/{pid}/files/text", json={"label": "A", "content": "A"}, headers=h)).json()["id"]
    r = await client.post(f"{base}/prizes", json={"name": "A", "weight": 1, "file_id": fid}, headers=h)
    assert r.status_code in (200, 201), r.text
    tid = (await client.post(f"/api/projects/{pid}/targets", json={"name": "そら"}, headers=h)).json()["id"]
    return base, tid


async def test_test_roll_on_draft_works_and_stays_draft(client, test_user_token):
    h = {"Authorization": f"Bearer {test_user_token}"}
    base, tid = await _draft_set(client, h)
    assert (await client.get(base, headers=h)).json()["status"] == "draft"

    r = await client.post(f"{base}/test-roll", json={"target_id": tid, "count": 1}, headers=h)

    assert r.status_code == 200, r.text
    assert sum(x["count"] for x in r.json()["items"]) == 1
    assert (await client.get(base, headers=h)).json()["status"] == "draft"


async def test_test_roll_on_draft_with_new_name_works(client, test_user_token):
    h = {"Authorization": f"Bearer {test_user_token}"}
    base, _ = await _draft_set(client, h)

    r = await client.post(f"{base}/test-roll", json={"name": "まだいない人", "count": 1}, headers=h)

    assert r.status_code == 200, r.text
    assert (await client.get(base, headers=h)).json()["status"] == "draft"


async def test_real_roll_on_draft_is_still_refused(client, test_user_token):
    h = {"Authorization": f"Bearer {test_user_token}"}
    base, tid = await _draft_set(client, h)

    r = await client.post(f"{base}/roll", json={"target_id": tid, "count": 1}, headers=h)

    assert r.status_code == 400
    assert "有効化" in r.json()["detail"]
    assert (await client.get(base, headers=h)).json()["status"] == "draft"
