"""#603・#611: 確定枠（per_draw）が 2 つあるガチャで、後の確定枠は前の確定枠で入れた景品も数える（端末の draw.ts と同じ、案 A）。
数える回の範囲は前の確定枠で置き換えたかどうかで変わらず、配ポスを連数に入れない確定枠は配ポスの無料の回を置き換えない。
前の確定枠で入れた景品は、後の確定枠で置き換えない。
S1・S2 は重み 0 で、ふだんの抽選には出ない（確定枠で名指しした時だけ）。だから引く物は必ず X になり、結果が決まる。"""
import pytest

from tests.test_pity_paid_124 import H, _activate, _gacha


@pytest.fixture(autouse=True)
def no_rate_limit(monkeypatch):
    from app.middleware import rate_limit as rl

    async def _allow(*a, **k):
        return None
    monkeypatch.setattr(rl, "check_rate_limit", _allow)


def _per_draw(index, n, need, pids):
    return {"type": "per_draw", "index": index, "draw_count": n, "minimum_count": need, "prize_ids": pids}


@pytest.mark.parametrize("path", ["roll", "test-roll"])
async def test_later_rule_counts_prizes_of_earlier_rule(client, test_user_token, test_project, test_target, path):
    h, pid, tid = H(test_user_token), test_project.id, test_target.id
    sid, base, ids = await _gacha(client, h, pid, [("X", 1), ("S1", 0), ("S2", 0)])
    await _activate(client, h, base, pity_enabled=True, pity_rules=[
        _per_draw(0, 3, 1, [ids["S1"]]), _per_draw(1, 3, 2, [ids["S1"], ids["S2"]])])
    r = await client.post(f"{base}/{path}?detail=rolls", json={"target_id": tid, "count": 3}, headers=h)
    assert r.status_code == 200, r.text
    got = [x["prize_id"] for x in r.json()["results"]]
    # 3 連のうち 2 個が S1・S2、1 個が X（2 つ目は 1 つ目の S1 を数え、1 個だけ足す）。1 つ目の S1 は残る
    assert got.count(ids["X"]) == 1 and ids["S1"] in got, got
    assert sum(1 for x in got if x in (ids["S1"], ids["S2"])) == 2, got


@pytest.mark.parametrize("path", ["roll", "test-roll"])
async def test_later_rule_does_not_replace_haipos_roll(client, test_user_token, test_project, test_target, path):
    h, pid, tid = H(test_user_token), test_project.id, test_target.id
    sid, base, ids = await _gacha(client, h, pid, [("X", 1), ("S1", 0), ("S2", 0)])
    await _activate(client, h, base, free_roll_count=1, pity_enabled=True, pity_rules=[
        _per_draw(0, 2, 1, [ids["S1"]]), _per_draw(1, 2, 1, [ids["S2"]])])
    r = await client.post(f"{base}/{path}?detail=rolls", json={"target_id": tid, "count": 2, "haipos": True}, headers=h)
    assert r.status_code == 200, r.text
    got = [x["prize_id"] for x in r.json()["results"]]
    # 有料の 2 回に S2・S1、配ポスの無料の 1 回（3 回目）は X のまま
    assert got == [ids["S2"], ids["S1"], ids["X"]], got
