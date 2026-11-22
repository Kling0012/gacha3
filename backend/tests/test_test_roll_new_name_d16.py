"""まだいない人の名前で試しに引ける（D16）。何も作らない・書かない。"""


async def _set(client, h, mode="repeatable"):
    pid = (await client.post("/api/projects", json={"name": "試し"}, headers=h)).json()["id"]
    sid = (await client.post(f"/api/projects/{pid}/gacha-sets", json={"name": "A", "draw_mode": mode, "probability_mode": "weight", "pt_per_roll": 100}, headers=h)).json()["id"]
    for i in range(3):
        fid = (await client.post(f"/api/projects/{pid}/files/text", json={"label": f"f{i}", "content": "x"}, headers=h)).json()["id"]
        await client.post(f"/api/projects/{pid}/gacha-sets/{sid}/prizes", json={"name": f"景品{i}", "weight": 1, "file_id": fid}, headers=h)
    await client.post(f"/api/projects/{pid}/gacha-sets/{sid}/activate", headers=h)
    return pid, sid


async def test_test_roll_with_new_name_creates_nothing(client, test_user_token):
    h = {"Authorization": f"Bearer {test_user_token}"}
    for mode in ("repeatable", "exhaustible_target"):
        pid, sid = await _set(client, h, mode)
        r = await client.post(f"/api/projects/{pid}/gacha-sets/{sid}/test-roll?detail=rolls", json={"name": "まだいない人", "count": 2}, headers=h)
        assert r.status_code == 200, r.text
        j = r.json()
        assert j["target_name"] == "まだいない人" and len(j["results"]) == 2
        ts = (await client.get(f"/api/projects/{pid}/targets", headers=h)).json()["items"]
        assert ts == []
        hist = (await client.get(f"/api/projects/{pid}/gacha-history", headers=h)).json()
        assert hist["total"] == 0


async def test_test_roll_needs_target_or_name(client, test_user_token):
    h = {"Authorization": f"Bearer {test_user_token}"}
    pid, sid = await _set(client, h)
    assert (await client.post(f"/api/projects/{pid}/gacha-sets/{sid}/test-roll?detail=rolls", json={"count": 1}, headers=h)).status_code == 400
    # 他のプロジェクトのガチャは 404
    pid2, _ = await _set(client, h)
    assert (await client.post(f"/api/projects/{pid2}/gacha-sets/{sid}/test-roll?detail=rolls", json={"name": "x", "count": 1}, headers=h)).status_code == 404
