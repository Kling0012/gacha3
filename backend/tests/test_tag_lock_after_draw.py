"""等級の確率の止め（段 0 の 4b、2026-12-08）: 抽選済みのガチャの景品が使う等級は、確率の変更と削除を断る。

等級の確率は固定確率のガチャで景品の出やすさを決めるので、確率に効く欄として止める。
等級の名前・色と、等級の追加は止めない（並びは #614 で止める）。使われていない等級は今まで通り直せる。
"""
H = lambda t: {"Authorization": f"Bearer {t}"}  # noqa: E731


async def _drawn_with_tags(client, h, pid, tid):
    """等級 SSR（景品が使う）と UR（どの景品も使わない）を持つガチャを 1 回引いた状態にする。"""
    s = (await client.post(f"/api/projects/{pid}/gacha-sets", json={"name": "等級", "draw_mode": "repeatable", "probability_mode": "weight"}, headers=h)).json()
    base = f"/api/projects/{pid}/gacha-sets/{s['id']}"
    tag = lambda name: client.post(f"/api/projects/{pid}/tags", json={"name": name, "gacha_set_id": s["id"], "probability": 10}, headers=h)  # noqa: E731
    used, unused = (await tag("SSR")).json()["id"], (await tag("UR")).json()["id"]
    assert (await client.post(f"{base}/prizes", json={"name": "A", "weight": 1, "tag_id": used}, headers=h)).status_code == 201
    assert (await client.post(f"{base}/activate", headers=h)).status_code == 200
    assert (await client.post(f"{base}/roll", json={"target_id": tid, "count": 1}, headers=h)).status_code == 200
    return f"/api/projects/{pid}/tags", used, unused


async def test_used_tag_probability_and_delete_rejected_after_draw(client, test_user_token, test_project, test_target):
    h = H(test_user_token)
    tags, used, _ = await _drawn_with_tags(client, h, test_project.id, test_target.id)
    r = await client.patch(f"{tags}/{used}", json={"probability": 20}, headers=h)
    assert r.status_code == 400 and "既にガチャ実行履歴" in r.json()["detail"], r.text
    r = await client.delete(f"{tags}/{used}", headers=h)
    assert r.status_code == 400 and "既にガチャ実行履歴" in r.json()["detail"], r.text
    left = (await client.get(tags, headers=h)).json()["items"]
    assert [t["probability"] for t in left if t["id"] == used] == [10.0]


async def test_unused_tag_can_change_probability_and_be_deleted_after_draw(client, test_user_token, test_project, test_target):
    h = H(test_user_token)
    tags, _, unused = await _drawn_with_tags(client, h, test_project.id, test_target.id)
    r = await client.patch(f"{tags}/{unused}", json={"probability": 20}, headers=h)
    assert r.status_code == 200 and r.json()["probability"] == 20.0, r.text
    assert (await client.delete(f"{tags}/{unused}", headers=h)).status_code == 204


async def test_used_tag_name_color_still_editable_after_draw(client, test_user_token, test_project, test_target):
    """名前・色は確率に効かないので止めない。同じ確率・同じ並びを送り直すのも変更ではないので通る（並びの変更は #614 で止める）。"""
    h = H(test_user_token)
    tags, used, _ = await _drawn_with_tags(client, h, test_project.id, test_target.id)
    order = [t["sort_order"] for t in (await client.get(tags, headers=h)).json()["items"] if t["id"] == used][0]
    r = await client.patch(f"{tags}/{used}", json={"name": "SSR+", "color": "#123456", "sort_order": order, "probability": 10}, headers=h)
    assert r.status_code == 200, r.text
    assert (r.json()["name"], r.json()["color"], r.json()["sort_order"]) == ("SSR+", "#123456", order)
