"""確定枠で置き換えて渡さなかった景品は、同じ回の「残り全部確定」で渡す（#536、端末の draw.ts と同じ）。
S は重み 0 で、ふだんの抽選には出ない（確定枠で名指しした時だけ）。だから引く物は必ず X になり、結果が決まる。"""
import pytest

from tests.test_pity_paid_124 import H, _activate, _gacha


@pytest.fixture(autouse=True)
def no_rate_limit(monkeypatch):
    from app.middleware import rate_limit as rl

    async def _allow(*a, **k):
        return None
    monkeypatch.setattr(rl, "check_rate_limit", _allow)


async def _setup(client, h, pid, draw_count, pity_count):
    sid, base, ids = await _gacha(client, h, pid, [("X", 1), ("S", 0)])
    await _activate(client, h, base, pity_enabled=True, pity_count=pity_count, pity_rules=[
        {"type": "per_draw", "index": 0, "draw_count": draw_count, "minimum_count": 1, "prize_ids": [ids["S"]]}])
    return base, ids


@pytest.mark.parametrize("path", ["roll", "test-roll"])
async def test_swapped_out_prize_given_by_all_remaining_pity(client, test_user_token, test_project, test_target, path):
    h, pid, tid = H(test_user_token), test_project.id, test_target.id
    base, ids = await _setup(client, h, pid, draw_count=1, pity_count=1)
    r = await client.post(f"{base}/{path}?detail=rolls", json={"target_id": tid, "count": 1}, headers=h)
    assert r.status_code == 200, r.text
    d = r.json()
    assert d["is_pity"] is True
    assert sorted(x["prize_id"] for x in d["results"]) == sorted([ids["X"], ids["S"]]), d["results"]


@pytest.mark.parametrize("path", ["roll", "test-roll"])
async def test_swapped_out_prize_still_held_not_given_twice(client, test_user_token, test_project, test_target, path):
    """置き換えた景品が同じ回に別にもう 1 個出ていれば、残り全部確定で重ねて渡さない。"""
    h, pid, tid = H(test_user_token), test_project.id, test_target.id
    base, ids = await _setup(client, h, pid, draw_count=2, pity_count=2)
    r = await client.post(f"{base}/{path}?detail=rolls", json={"target_id": tid, "count": 2}, headers=h)
    assert r.status_code == 200, r.text
    d = r.json()
    assert d["is_pity"] is True
    assert sorted(x["prize_id"] for x in d["results"]) == sorted([ids["X"], ids["S"]]), d["results"]
