"""回した後でも値段は変えられ、前の記録の pt は変わらない（#143）。"""


async def test_price_editable_after_rolls_keeps_past_pt(client, test_user_token):
    h = {"Authorization": f"Bearer {test_user_token}"}
    pid = (await client.post("/api/projects", json={"name": "値段"}, headers=h)).json()["id"]
    sid = (await client.post(f"/api/projects/{pid}/gacha-sets", json={"name": "A", "draw_mode": "repeatable", "probability_mode": "weight", "pt_per_roll": 100}, headers=h)).json()["id"]
    await client.post(f"/api/projects/{pid}/gacha-sets/{sid}/prizes", json={"name": "はずれ", "weight": 1, "is_lose": True}, headers=h)
    await client.post(f"/api/projects/{pid}/gacha-sets/{sid}/activate", headers=h)
    t = (await client.post(f"/api/projects/{pid}/targets", json={"name": "そら"}, headers=h)).json()
    assert (await client.post(f"/api/projects/{pid}/gacha-sets/{sid}/roll", json={"target_id": t["id"], "count": 2}, headers=h)).status_code == 200

    def total(ts):
        return next(x for x in ts if x["id"] == t["id"])["total_pt_spent"]

    before = total((await client.get(f"/api/projects/{pid}/targets", headers=h)).json()["items"])
    assert before == 200
    r = await client.patch(f"/api/projects/{pid}/gacha-sets/{sid}", json={"pt_per_roll": 300, "bundles": [{"rolls": 11, "pt": 3000}], "completion_pt": 9000}, headers=h)
    assert r.status_code == 200, r.text
    assert r.json()["pt_per_roll"] == 300
    assert total((await client.get(f"/api/projects/{pid}/targets", headers=h)).json()["items"]) == 200
    # 新しい値段で引いた分だけ増える
    await client.post(f"/api/projects/{pid}/gacha-sets/{sid}/roll", json={"target_id": t["id"], "count": 1}, headers=h)
    assert total((await client.get(f"/api/projects/{pid}/targets", headers=h)).json()["items"]) == 500
    # 抽選に関わる項目は今まで通り止める
    assert (await client.patch(f"/api/projects/{pid}/gacha-sets/{sid}", json={"pt_per_roll": 400, "draw_mode": "exhaustible_set"}, headers=h)).status_code == 400
