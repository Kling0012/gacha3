"""#575: 「無料で引く」（is_free_draw）の回は、払った pt も有料の連数も 0 として天井を数える。
累計 pt の天井（total_pt）は無料の回では出ず、確定枠（per_draw）も付かない。応答の paid_rolls も 0。
B・S は重み 0 で、ふだんの抽選には出ない（天井で名指しした時だけ）。"""
import pytest

from tests.test_pity_paid_124 import H, _activate, _gacha


@pytest.fixture(autouse=True)
def no_rate_limit(monkeypatch):
    from app.middleware import rate_limit as rl

    async def _allow(*a, **k):
        return None
    monkeypatch.setattr(rl, "check_rate_limit", _allow)


async def _roll(client, base, h, path, body):
    r = await client.post(f"{base}/{path}?detail=rolls", json=body, headers=h)
    assert r.status_code == 200, r.text
    return r.json()


def _pity(d):
    return [x["prize_id"] for x in d["results"] if x["is_pity"]]


async def test_free_draw_does_not_fire_total_pt_twice(client, test_user_token, test_project, test_target):
    h, pid, tid = H(test_user_token), test_project.id, test_target.id
    sid, base, ids = await _gacha(client, h, pid, [("X", 1), ("B", 0)], pt_per_roll=100)
    await _activate(client, h, base, pity_enabled=True, pity_rules=[
        {"type": "total_pt", "index": 0, "n": 1000, "quantity": 1, "prize_ids": [ids["B"]]}])

    d = await _roll(client, base, h, "roll", {"target_id": tid, "count": 10, "is_free_draw": True})
    assert _pity(d) == [], d["results"]
    assert d["paid_rolls"] == 0

    # 有料の 10 連（本当に 1000 pt）で 1 回だけ出る
    d = await _roll(client, base, h, "roll", {"target_id": tid, "count": 10})
    assert _pity(d) == [ids["B"]], d["results"]
    assert d["paid_rolls"] == 10


@pytest.mark.parametrize("path", ["roll", "test-roll"])
async def test_free_draw_gets_no_per_draw_pity(client, test_user_token, test_project, test_target, path):
    h, pid, tid = H(test_user_token), test_project.id, test_target.id
    sid, base, ids = await _gacha(client, h, pid, [("X", 1), ("S", 0)], pt_per_roll=100)
    await _activate(client, h, base, pity_enabled=True, pity_rules=[
        {"type": "per_draw", "index": 0, "draw_count": 10, "minimum_count": 1, "prize_ids": [ids["S"]]}])

    d = await _roll(client, base, h, path, {"target_id": tid, "count": 10, "is_free_draw": True})
    assert _pity(d) == [], d["results"]
    assert d["paid_rolls"] == 0

    # 有料の 10 連では今までどおり付く
    d = await _roll(client, base, h, path, {"target_id": tid, "count": 10})
    assert _pity(d) == [ids["S"]], d["results"]
