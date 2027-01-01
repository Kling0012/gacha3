"""#614: 一度引いたガチャでは、レアリティの並び（sort_order）を変えられない。

天井の「〜以上」はサーバーでは保存した時のレアリティの一覧（tag_ids）で数えるので、引いた後に並びを変えると
画面の言い方と実際の中身がずれる。引いた後は確率に効く物を変えない、という決まりに合わせて 400 で断る。
名前・色は今まで通り直せる。まだ引いていないガチャは並べ替えられる。
"""
H = lambda t: {"Authorization": f"Bearer {t}"}  # noqa: E731

MSG = "既にガチャ実行履歴があるため、レアリティの並びは変更できません。複製して調整してください"


async def _gacha_with_tags(client, h, pid):
    s = (await client.post(f"/api/projects/{pid}/gacha-sets", json={"name": "並び", "draw_mode": "repeatable", "probability_mode": "weight"}, headers=h)).json()
    base = f"/api/projects/{pid}/gacha-sets/{s['id']}"
    tag = lambda name, order: client.post(f"/api/projects/{pid}/tags", json={"name": name, "gacha_set_id": s["id"], "sort_order": order}, headers=h)  # noqa: E731
    r, sr = (await tag("R", 1)).json()["id"], (await tag("SR", 2)).json()["id"]
    assert (await client.post(f"{base}/prizes", json={"name": "A", "weight": 1, "tag_id": r}, headers=h)).status_code == 201
    assert (await client.post(f"{base}/activate", headers=h)).status_code == 200
    return base, f"/api/projects/{pid}/tags", r, sr


async def _orders(client, h, tags):
    return {t["id"]: t["sort_order"] for t in (await client.get(tags, headers=h)).json()["items"]}


async def test_reorder_refused_after_draw(client, test_user_token, test_project, test_target):
    pid, tid = test_project.id, test_target.id
    h = H(test_user_token)
    base, tags, r, sr = await _gacha_with_tags(client, h, pid)
    assert (await client.post(f"{base}/roll", json={"target_id": tid, "count": 1}, headers=h)).status_code == 200
    # 景品を使うレアリティも、使わないレアリティも、並びは動かせない
    for tag_id, order in ((r, 5), (sr, 0)):
        res = await client.patch(f"{tags}/{tag_id}", json={"sort_order": order}, headers=h)
        assert res.status_code == 400, res.text
        assert res.json()["detail"] == MSG
    assert (await _orders(client, h, tags)) == {r: 1, sr: 2}
    # 名前・色と、同じ並びの送り直しは通る
    res = await client.patch(f"{tags}/{sr}", json={"name": "SR+", "color": "#123456", "sort_order": 2}, headers=h)
    assert res.status_code == 200, res.text
    assert (res.json()["name"], res.json()["sort_order"]) == ("SR+", 2)


async def test_reorder_allowed_before_draw(client, test_user_token, test_project):
    h = H(test_user_token)
    _, tags, r, sr = await _gacha_with_tags(client, h, test_project.id)
    assert (await client.patch(f"{tags}/{r}", json={"sort_order": 3}, headers=h)).status_code == 200
    assert (await _orders(client, h, tags)) == {r: 3, sr: 2}
