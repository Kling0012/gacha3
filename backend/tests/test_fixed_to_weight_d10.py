"""固定確率のガチャを同じ確率の重みへ写す（D10・#133）。"""


async def _fixed(client, h):
    pid = (await client.post("/api/projects", json={"name": "固定"}, headers=h)).json()["id"]
    ssr = (await client.post(f"/api/projects/{pid}/tags", json={"name": "SSR", "sort_order": 2, "probability": 10}, headers=h)).json()["id"]
    n = (await client.post(f"/api/projects/{pid}/tags", json={"name": "N", "sort_order": 1, "probability": 90}, headers=h)).json()["id"]
    sets = []
    for name in ("A", "B"):
        sid = (await client.post(f"/api/projects/{pid}/gacha-sets", json={"name": name, "draw_mode": "repeatable", "probability_mode": "fixed"}, headers=h)).json()["id"]
        for label, tag in (("SSR景品", ssr), ("N景品1", n), ("N景品2", n)):
            fid = (await client.post(f"/api/projects/{pid}/files/text", json={"label": f"{name}{label}", "content": "x"}, headers=h)).json()["id"]
            r = await client.post(f"/api/projects/{pid}/gacha-sets/{sid}/prizes", json={"name": f"{name}{label}", "weight": 1, "tag_id": tag, "file_id": fid}, headers=h)
            assert r.status_code in (200, 201), r.text
        sets.append(sid)
    return pid, sets


async def test_fixed_to_weight_keeps_probabilities_and_isolates(client, test_user_token):
    h = {"Authorization": f"Bearer {test_user_token}"}
    pid, (a, b) = await _fixed(client, h)
    r = await client.post(f"/api/projects/{pid}/gacha-sets/{a}/to-weight", headers=h)
    assert r.status_code == 200, r.text
    j = r.json()
    assert j["probability_mode"] == "weight"
    w = {p["name"]: p["weight"] for p in j["prizes"]}
    assert w == {"ASSR景品": 1000, "AN景品1": 4500, "AN景品2": 4500}
    # 写した後に重みを変えても、もう 1 つの固定確率のガチャは固定のまま
    sb = (await client.get(f"/api/projects/{pid}/gacha-sets/{b}", headers=h)).json()
    assert sb["probability_mode"] == "fixed"
    assert sorted(round(p["calculated_probability"], 2) for p in sb["prizes"]) == [10.0, 45.0, 45.0]
    # 重み方式は何もしない
    assert (await client.post(f"/api/projects/{pid}/gacha-sets/{a}/to-weight", headers=h)).json()["prizes"][0]["weight"] in (1000, 4500)


async def test_fixed_to_weight_refused_after_rolls(client, test_user_token):
    h = {"Authorization": f"Bearer {test_user_token}"}
    pid, (a, _) = await _fixed(client, h)
    assert (await client.post(f"/api/projects/{pid}/gacha-sets/{a}/activate", headers=h)).status_code == 200
    t = (await client.post(f"/api/projects/{pid}/targets", json={"name": "そら"}, headers=h)).json()
    assert (await client.post(f"/api/projects/{pid}/gacha-sets/{a}/roll", json={"target_id": t["id"], "count": 1}, headers=h)).status_code == 200
    assert (await client.post(f"/api/projects/{pid}/gacha-sets/{a}/to-weight", headers=h)).status_code == 400
