"""#120: 配ポスの無料分は同じリスナーに 1 回だけ（試しは数えない）。"""


async def _set(client, h):
    pid = (await client.post("/api/projects", json={"name": "p"}, headers=h)).json()["id"]
    sid = (await client.post(f"/api/projects/{pid}/gacha-sets", json={"name": "A", "draw_mode": "repeatable", "probability_mode": "weight", "free_roll_count": 2}, headers=h)).json()["id"]
    await client.patch(f"/api/projects/{pid}/gacha-sets/{sid}", json={"free_roll_count": 2}, headers=h)
    fid = (await client.post(f"/api/projects/{pid}/files/text", json={"label": "x", "content": "x"}, headers=h)).json()["id"]
    await client.post(f"/api/projects/{pid}/gacha-sets/{sid}/prizes", json={"name": "x", "weight": 1, "file_id": fid}, headers=h)
    await client.post(f"/api/projects/{pid}/gacha-sets/{sid}/activate", headers=h)
    tid = (await client.post(f"/api/projects/{pid}/targets", json={"name": "そら"}, headers=h)).json()["id"]
    return pid, sid, tid


async def test_haipos_only_once(client, test_user_token):
    h = {"Authorization": f"Bearer {test_user_token}"}
    pid, sid, tid = await _set(client, h)
    url = f"/api/projects/{pid}/gacha-sets/{sid}"
    # 試しは何回でも、記録しない
    assert (await client.post(f"{url}/test-roll", json={"target_id": tid, "count": 1, "haipos": True}, headers=h)).status_code == 200
    r1 = await client.post(f"{url}/roll", json={"target_id": tid, "count": 1, "haipos": True}, headers=h)
    assert r1.status_code == 200, r1.text
    assert r1.json()["haipos_rolls"] == 2
    r2 = await client.post(f"{url}/roll", json={"target_id": tid, "count": 1, "haipos": True}, headers=h)
    assert r2.status_code == 409, r2.text
    assert "配ポス" in r2.json()["detail"]
    # 配ポスなしならまだ引ける
    assert (await client.post(f"{url}/roll", json={"target_id": tid, "count": 1}, headers=h)).status_code == 200
