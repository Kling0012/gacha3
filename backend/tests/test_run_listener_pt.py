"""回す画面の見直し（利用者 2026-11-21 16:12〜16:38）: 名前の比べ方・連数からの pt・全履歴からの残り・確定枠の配ポス算入。"""
from app.services.names import name_key
from app.services.pt import cost_for_rolls
from tests.test_p0_integration import _setup


def test_name_key():
    assert name_key("ミルク ちゃん") == name_key("ﾐﾙｸ　ちゃん") == name_key("ミルクちゃん")
    assert name_key("Milk") == name_key("ｍｉｌｋ")
    assert name_key("   ") == ""


def test_cost_for_rolls_cheapest():
    b = [{"rolls": 11, "pt": 1000}]
    assert cost_for_rolls(11, 100, b) == 1000
    assert cost_for_rolls(12, 100, b) == 1100
    assert cost_for_rolls(10, 100, b) == 1000  # 10 連は単発 10 回
    assert cost_for_rolls(22, 100, b) == 2000
    assert cost_for_rolls(5, None, b) == 0


async def test_same_name_blocked_create_and_rename(client, test_user_token, test_project):
    h = {"Authorization": f"Bearer {test_user_token}"}
    url = f"/api/projects/{test_project.id}/targets"
    a = (await client.post(url, json={"name": "ミルク ちゃん"}, headers=h)).json()
    assert a["name"] == "ミルク ちゃん"  # 打ったまま保存
    r = await client.post(url, json={"name": "ﾐﾙｸちゃん"}, headers=h)
    assert r.status_code == 400 and "ミルク ちゃん" in r.json()["detail"]
    assert (await client.post(url, json={"name": "  "}, headers=h)).status_code == 422
    b = (await client.post(url, json={"name": "こはる"}, headers=h)).json()
    r = await client.patch(f"{url}/{b['id']}", json={"name": "ミルクちゃん"}, headers=h)
    assert r.status_code == 400
    assert (await client.patch(f"{url}/{a['id']}", json={"name": "ミルクちゃん"}, headers=h)).status_code == 200  # 自分自身はよい


async def test_count_records_pt_and_progress(client, test_user_token, test_project, test_target):
    base, h, ids = await _setup(client, test_user_token, test_project.id, pt_per_roll=100, bundle=(11, 1000))
    r = (await client.post(f"{base}/roll?detail=rolls", json={"target_id": test_target.id, "count": 12}, headers=h)).json()
    assert r["pt_spent"] == 1100
    t = (await client.get(f"/api/projects/{test_project.id}/targets", headers=h)).json()["items"][0]
    assert t["total_pt_spent"] == 1100
    # 試し引きは記録しない
    await client.post(f"{base}/test-roll?detail=rolls", json={"target_id": test_target.id, "count": 5}, headers=h)
    pg = (await client.get(f"{base}/progress?target_id={test_target.id}", headers=h)).json()
    assert pg["rolls"] == 12 and pg["pt_spent"] == 1100 and pg["owned_prize_ids"]


async def test_progress_counts_all_history_not_200(client, test_user_token, test_project, test_target):
    base, h, ids = await _setup(client, test_user_token, test_project.id, pt_per_roll=None, bundle=None)
    for _ in range(3):
        await client.post(f"{base}/roll?detail=rolls", json={"target_id": test_target.id, "count": 100}, headers=h)
    pg = (await client.get(f"{base}/progress?target_id={test_target.id}", headers=h)).json()
    assert pg["rolls"] == 300 and pg["pt_spent"] == 0


async def test_per_draw_include_haipos(client, test_user_token):
    """1 回で 3 連以上なら SSR 確定。有料 2 連＋配ポス 1 連。入れるなら確定、入れない（既定）なら確定しない。"""
    h = {"Authorization": f"Bearer {test_user_token}"}
    for inc in (False, True):
        pid = (await client.post("/api/projects", json={"name": f"p{inc}"}, headers=h)).json()["id"]
        tid = (await client.post(f"/api/projects/{pid}/targets", json={"name": f"みるく{inc}"}, headers=h)).json()["id"]  # 名前は配信者全体で 1 人（D1）

        def rules(n, ssr, common, rare, inc=inc):
            rule = {"type": "per_draw", "index": 0, "draw_count": 3, "minimum_count": 1, "tag_ids": [ssr["id"]]}
            if inc:
                rule["include_haipos"] = True
            return [rule]
        # SSR の重みは 0（ふだんは出ない）＝出たら確定枠のおかげ
        base, h, ids = await _setup(client, test_user_token, pid, rules=rules, weights=(1000, 0))
        s = (await client.get(base, headers=h)).json()
        assert bool(s["pity_rules"][0].get("include_haipos")) is inc
        assert (await client.patch(base, json={"free_roll_count": 1}, headers=h)).status_code == 200
        res = await client.post(f"{base}/roll?detail=rolls", json={"target_id": tid, "count": 2, "haipos": True}, headers=h)
        assert res.status_code == 200, res.text
        got = [x for x in res.json()["results"] if x["prize_name"] == "レア"]
        assert (len(got) == 1) is inc, (inc, res.json()["results"])
