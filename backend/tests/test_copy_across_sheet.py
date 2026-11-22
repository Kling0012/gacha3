"""作るシート: 別のプロジェクトのガチャからコピーする（設計案 6 章）。"""


async def _src(client, h, mode="weight"):
    pid = (await client.post("/api/projects", json={"name": "元"}, headers=h)).json()["id"]
    ssr = (await client.post(f"/api/projects/{pid}/tags", json={"name": "SSR", "color": "#f59e0b", "sort_order": 2, "probability": 20}, headers=h)).json()["id"]
    n = (await client.post(f"/api/projects/{pid}/tags", json={"name": "N", "sort_order": 1, "probability": 80}, headers=h)).json()["id"]
    sid = (await client.post(f"/api/projects/{pid}/gacha-sets", json={"name": "夏ガチャ", "draw_mode": "repeatable", "probability_mode": mode, "pt_per_roll": 300, "completion_pt": 9000}, headers=h)).json()["id"]
    fid = (await client.post(f"/api/projects/{pid}/files/text", json={"label": "しおり", "content": "https://x"}, headers=h)).json()["id"]
    await client.post(f"/api/projects/{pid}/gacha-sets/{sid}/prizes", json={"name": "しおり", "weight": 1, "file_id": fid, "tag_id": ssr}, headers=h)
    await client.post(f"/api/projects/{pid}/gacha-sets/{sid}/prizes", json={"name": "はずれ", "weight": 4, "is_lose": True, "tag_id": n}, headers=h)
    return pid, sid, fid


async def test_copy_from_other_project(client, test_user_token):
    h = {"Authorization": f"Bearer {test_user_token}"}
    src_pid, sid, fid = await _src(client, h)
    dst = (await client.post("/api/projects", json={"name": "先"}, headers=h)).json()["id"]
    r = await client.post(f"/api/projects/{dst}/gacha-sets/{sid}/copy", json={"name": "冬ガチャ", "draw_mode": "exhaustible_set"}, headers=h)
    assert r.status_code in (200, 201), r.text
    j = r.json()
    assert j["project_id"] == dst and j["name"] == "冬ガチャ" and j["draw_mode"] == "exhaustible_set" and j["status"] == "draft"
    assert j["pt_per_roll"] == 300 and j["comp_pt" if "comp_pt" in j else "completion_pt"] == 9000
    files = (await client.get(f"/api/projects/{dst}/files", headers=h)).json()
    items = files["items"] if isinstance(files, dict) else files
    # 景品ファイルは配信者全体のライブラリ（2026-11-22）: 同じ配信者のコピーは同じファイルをそのまま使う
    assert [f["original_name"] for f in items] == ["しおり"] and items[0]["id"] == fid
    tj = (await client.get(f"/api/projects/{dst}/tags", headers=h)).json()
    tags = {t["name"] for t in (tj["items"] if isinstance(tj, dict) and "items" in tj else tj.get("tags", tj) if isinstance(tj, dict) else tj)}
    assert {"SSR", "N"} <= tags
    pz = {p["name"]: p for p in j["prizes"]}
    assert pz["しおり"]["file_id"] == items[0]["id"]
    # 元は変わらない
    assert (await client.get(f"/api/projects/{src_pid}/gacha-sets/{sid}", headers=h)).json()["project_id"] == src_pid
    # 元のプロジェクトを消しても、景品ファイルは残りコピー先のガチャで使える
    assert (await client.delete(f"/api/projects/{src_pid}", headers=h)).status_code in (200, 204)
    left = ((await client.get(f"/api/projects/{dst}/files", headers=h)).json()).get("items", [])
    assert [f["id"] for f in left] == [fid] and left[0]["project_id"] is None


async def test_copy_fixed_becomes_same_weights(client, test_user_token):
    h = {"Authorization": f"Bearer {test_user_token}"}
    _, sid, _ = await _src(client, h, "fixed")
    dst = (await client.post("/api/projects", json={"name": "先"}, headers=h)).json()["id"]
    j = (await client.post(f"/api/projects/{dst}/gacha-sets/{sid}/copy", json={}, headers=h)).json()
    assert j["probability_mode"] == "weight"
    assert {p["name"]: p["weight"] for p in j["prizes"]} == {"しおり": 2000, "はずれ": 8000}


async def test_cannot_copy_others_gacha(client, test_user_token, test_other_user_token):
    h = {"Authorization": f"Bearer {test_user_token}"}
    _, sid, _ = await _src(client, h)
    ha = {"Authorization": f"Bearer {test_other_user_token}"}
    other = (await client.post("/api/projects", json={"name": "他人"}, headers=ha)).json()["id"]
    assert (await client.post(f"/api/projects/{other}/gacha-sets/{sid}/copy", json={}, headers=ha)).status_code == 404
