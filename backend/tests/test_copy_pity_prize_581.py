"""#581: 天井で「この景品」を渡す決まりのあるガチャを複製したら、決まりの景品の参照（prize_ids・ui.prize_id）も
複製した景品へ付け替える。同じイベントの中での複製と、ほかのイベントへの複製（作るシート）の両方。"""
from tests.test_p0_integration import _setup


def _prize_rule(n, ssr, common, rare):
    # 1 回ごとに「レア」を 1 個（画面の「景品を指定」= prize_ids）
    return [{"index": 0, "type": "every_n", "every_n": 1, "quantity": 1, "prize_ids": [rare["id"]],
             "ui": {"kind": "prize", "prize_id": rare["id"]}}]


def _all_shapes(n, ssr, common, rare):
    # 景品を指す決まりは、どの種類でも prize_ids と画面用の ui.prize_id を持つ
    p = lambda **kw: dict(kw, prize_ids=[rare["id"]], ui={"kind": "prize", "prize_id": rare["id"]})
    return [p(index=0, type="every_n", every_n=1, quantity=1),
            p(index=1, type="total_count", total_count=50, quantity=1),
            p(index=2, type="total_pt", n=5000, quantity=1),
            p(index=3, type="per_draw", draw_count=10, minimum_count=1)]


async def _pity_count(client, h, base, tid):
    r = await client.post(f"{base}/roll?detail=rolls", json={"target_id": tid, "count": 1}, headers=h)
    assert r.status_code == 200, r.text
    return sum(1 for x in r.json()["results"] if x.get("is_pity"))


async def _check(client, h, pid, new_set, tid):
    nbase = f"/api/projects/{pid}/gacha-sets/{new_set['id']}"
    new_rare = [p for p in new_set["prizes"] if p["name"] == "レア"][0]
    rule = new_set["pity_rules"][0]
    assert (rule["prize_ids"], rule["ui"]["prize_id"]) == ([new_rare["id"]], new_rare["id"]), new_set["pity_rules"]
    assert (await client.post(f"{nbase}/activate", headers=h)).status_code == 200
    assert await _pity_count(client, h, nbase, tid) == 1


async def test_copy_same_event_keeps_prize_pity(client, test_user_token, test_project):
    pid = test_project.id
    base, h, _ = await _setup(client, test_user_token, pid, rules=_prize_rule)
    t = (await client.post(f"/api/projects/{pid}/targets", json={"name": "ゆき"}, headers=h)).json()
    assert await _pity_count(client, h, base, t["id"]) == 1  # 元のガチャでは天井が出る
    r = await client.post(f"{base}/copy", json={}, headers=h)
    assert r.status_code == 201, r.text
    await _check(client, h, pid, r.json(), t["id"])


async def test_copy_other_event_keeps_prize_pity(client, test_user_token, test_project):
    base, h, _ = await _setup(client, test_user_token, test_project.id, rules=_prize_rule)
    sid = base.rsplit("/", 1)[-1]
    pid2 = (await client.post("/api/projects", json={"name": "次の企画"}, headers=h)).json()["id"]
    t = (await client.post(f"/api/projects/{pid2}/targets", json={"name": "ゆき"}, headers=h)).json()
    r = await client.post(f"/api/projects/{pid2}/gacha-sets/{sid}/copy", json={}, headers=h)
    assert r.status_code == 201, r.text
    await _check(client, h, pid2, r.json(), t["id"])


async def _assert_all_remapped(new_set, old_rare_id):
    new_rare = [p for p in new_set["prizes"] if p["name"] == "レア"][0]["id"]
    assert new_rare != old_rare_id
    assert [(r["type"], r["prize_ids"], r["ui"]["prize_id"]) for r in new_set["pity_rules"]] == [
        (t, [new_rare], new_rare) for t in ("every_n", "total_count", "total_pt", "per_draw")]


async def test_copy_remaps_prize_refs_in_every_rule_shape(client, test_user_token, test_project):
    pid = test_project.id
    base, h, ids = await _setup(client, test_user_token, pid, rules=_all_shapes)
    sid = base.rsplit("/", 1)[-1]
    r = await client.post(f"{base}/copy", json={}, headers=h)
    assert r.status_code == 201, r.text
    await _assert_all_remapped(r.json(), ids["rare"]["id"])
    pid2 = (await client.post("/api/projects", json={"name": "次の企画"}, headers=h)).json()["id"]
    r = await client.post(f"/api/projects/{pid2}/gacha-sets/{sid}/copy", json={}, headers=h)
    assert r.status_code == 201, r.text
    await _assert_all_remapped(r.json(), ids["rare"]["id"])
