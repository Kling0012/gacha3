"""好きな物と交換の天井: every_n・total_count・total_pt で pending が出来て、選ぶと受け取りに入る（#106）。"""
from tests.test_p0_integration import _setup


async def _pending(client, base, h):
    return (await client.get(f"{base}/pity-grants?status=pending", headers=h)).json()["items"]


async def test_every_n_choice_makes_grant_each_time(client, test_user_token, test_project, test_target):
    base, h, ids = await _setup(client, test_user_token, test_project.id, rules=lambda **k: [{"type": "every_n", "index": 0, "every_n": 5, "quantity": 1, "reward": "choice"}])
    d = (await client.post(f"{base}/roll", json={"target_id": test_target.id, "count": 10}, headers=h)).json()
    assert d["pity_pending"] == 2
    assert len(await _pending(client, base, h)) == 2
    d = (await client.post(f"{base}/roll", json={"target_id": test_target.id, "count": 5}, headers=h)).json()
    assert d["pity_pending"] == 3
    # 試し引きは書かない
    t = (await client.post(f"{base}/test-roll", json={"target_id": test_target.id, "count": 5}, headers=h)).json()
    assert t["pity_pending"] == 1
    assert len(await _pending(client, base, h)) == 3


async def test_total_pt_and_total_count_choice_once(client, test_user_token, test_project, test_target):
    base, h, ids = await _setup(client, test_user_token, test_project.id, rules=lambda **k: [
        {"type": "total_pt", "index": 0, "n": 1000, "quantity": 2, "reward": "choice"},
        {"type": "total_count", "index": 1, "total_count": 3, "quantity": 1, "reward": "choice"},
    ])
    d = (await client.post(f"{base}/roll", json={"target_id": test_target.id, "pt": 1000}, headers=h)).json()
    assert d["pity_pending"] == 3  # pt 天井 2 + 回数天井 1（11 連で 3 をまたぐ）
    d = (await client.post(f"{base}/roll", json={"target_id": test_target.id, "pt": 1000}, headers=h)).json()
    assert d["pity_pending"] == 3  # どちらも 1 回だけ


async def test_choose_puts_prize_on_receive_page(client, test_user_token, test_project, test_target):
    base, h, ids = await _setup(client, test_user_token, test_project.id, weights=(1000, 1), rules=lambda **k: [{"type": "every_n", "index": 0, "every_n": 2, "quantity": 1, "reward": "choice"}])
    await client.post(f"{base}/roll", json={"target_id": test_target.id, "count": 4}, headers=h)
    g = await _pending(client, base, h)
    assert len(g) == 2
    for x in g:
        r = await client.post(f"{base}/pity-grants/{x['id']}/choose", json={"prize_id": ids["rare"]["id"]}, headers=h)
        assert r.status_code == 200, r.text
    assert await _pending(client, base, h) == []
    page = (await client.get(f"/api/dl/{test_target.dl_token}")).json()
    names = [x["original_name"] for x in page["files"] + page["text_entries"]]
    assert "レア" in names


async def test_per_draw_choice_still_rejected(client, test_user_token, test_project):
    base, h, _ = await _setup(client, test_user_token, test_project.id)
    r = await client.patch(base, json={"pity_enabled": True, "pity_rules": [{"type": "per_draw", "index": 0, "draw_count": 10, "minimum_count": 1, "reward": "choice"}]}, headers=h)
    assert r.status_code in (400, 422)
