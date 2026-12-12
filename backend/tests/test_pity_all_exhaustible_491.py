"""残り全部確定の天井: 引切（ガチャ全体）は他の人が引いた景品を渡さず、ファイルの無い当たりも渡す（#491）。"""
from collections import Counter

import pytest

from tests.test_pity_paid_124 import H, _activate, _gacha


@pytest.fixture(autouse=True)
def no_rate_limit(monkeypatch):
    from app.middleware import rate_limit as rl

    async def _allow(*a, **k):
        return None
    monkeypatch.setattr(rl, "check_rate_limit", _allow)


async def test_set_exhaustible_pity_skips_prizes_others_drew(client, db_session, test_user_token, test_project, test_target, test_target2):
    h = H(test_user_token)
    pid = test_project.id
    sid, base, ids = await _gacha(client, h, pid, [("A", 1), ("B", 1), ("C", 1), ("D", 1)], draw_mode="exhaustible_set")
    await _activate(client, h, base, pity_enabled=True, pity_count=2)
    r1 = await client.post(f"{base}/roll?detail=rolls", json={"target_id": test_target.id, "count": 1}, headers=h)
    assert r1.status_code == 200, r1.text
    r2 = await client.post(f"{base}/roll?detail=rolls", json={"target_id": test_target2.id, "count": 2}, headers=h)
    assert r2.status_code == 200, r2.text
    got = [x["prize_id"] for x in r1.json()["results"] + r2.json()["results"]]
    pity = [x["prize_id"] for x in r2.json()["results"] if x["is_pity"]]
    assert Counter(got) == Counter([ids["A"], ids["B"], ids["C"], ids["D"]])  # ガチャの中で重ならない
    assert len(pity) == 1


async def test_pity_grants_prize_without_file(client, db_session, test_user_token, test_project, test_target):
    h = H(test_user_token)
    pid = test_project.id
    sid, base, ids = await _gacha(client, h, pid, [("A", 1)])
    r = await client.post(f"{base}/prizes", json={"name": "未設定", "weight": 0}, headers=h)
    assert r.status_code in (200, 201), r.text
    none_id = r.json()["id"]
    await _activate(client, h, base, pity_enabled=True, pity_count=1)
    r = await client.post(f"{base}/roll?detail=rolls", json={"target_id": test_target.id, "count": 1}, headers=h)
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["is_pity"] is True
    assert [x["prize_id"] for x in body["results"] if x["is_pity"]] == [none_id]
    assert None not in body["summary"]["file_ids"]
    # もう持っているので、次に天井が来ても 2 回目は渡さない（同じ人・繰り返し）
    r = await client.post(f"{base}/roll?detail=rolls", json={"target_id": test_target.id, "count": 1}, headers=h)
    assert [x for x in r.json()["results"] if x["is_pity"]] == []


async def test_target_exhaustible_pity_gives_rest_and_leaves_none(client, db_session, test_user_token, test_project, test_target, test_target2):
    h = H(test_user_token)
    pid = test_project.id
    sid, base, ids = await _gacha(client, h, pid, [("A", 1), ("B", 1), ("C", 1)], draw_mode="exhaustible_target")
    await _activate(client, h, base, pity_enabled=True, pity_count=1)
    for t in (test_target.id, test_target2.id):
        r = await client.post(f"{base}/roll?detail=rolls", json={"target_id": t, "count": 1}, headers=h)
        assert r.status_code == 200, r.text
        assert sorted(x["prize_id"] for x in r.json()["results"]) == sorted([ids["A"], ids["B"], ids["C"]])
        assert r.json()["remaining_rolls"] == 0  # 天井で渡した物も引いた物として数える（前は 2 と出ていた）
