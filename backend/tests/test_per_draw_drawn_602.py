"""#602: 「◯連で確定」（per_draw）は、頼んだ連数ではなく、その回に実際に引けた回数で届いたかを見る（端末の draw.ts と同じ）。
在庫切れで頼んだより少なく引けた回には効かない。配ポスを連数に入れる決まりでも、実際に引けた配ポスの回数だけ足す。"""
import pytest

from tests.test_pity_paid_124 import H, _activate, _gacha


@pytest.fixture(autouse=True)
def no_rate_limit(monkeypatch):
    from app.middleware import rate_limit as rl

    async def _allow(*a, **k):
        return None
    monkeypatch.setattr(rl, "check_rate_limit", _allow)


async def _set_up(client, h, pid, stock, **patch):
    """X（重み 1、在庫 stock）と S（重み 0、確定枠でだけ出る）。"""
    sid, base, ids = await _gacha(client, h, pid, [("X", 1), ("S", 0)])
    r = await client.patch(f"/api/projects/{pid}/files/{ids['fX']}/stock", json={"stock_quantity": stock}, headers=h)
    assert r.status_code == 200, r.text
    return base, ids


@pytest.mark.parametrize("path", ["roll", "test-roll"])
async def test_per_draw_uses_drawn_paid_rolls(client, test_user_token, test_project, test_target, path):
    """10 連を頼んで在庫切れで 3 連しか引けない回は「10 連で S 確定」に届かない。"""
    h, pid, tid = H(test_user_token), test_project.id, test_target.id
    base, ids = await _set_up(client, h, pid, 3)
    await _activate(client, h, base, pt_per_roll=100, pity_enabled=True, pity_rules=[
        {"type": "per_draw", "index": 0, "draw_count": 10, "minimum_count": 1, "prize_ids": [ids["S"]]}])
    r = await client.post(f"{base}/{path}?detail=rolls", json={"target_id": tid, "count": 10}, headers=h)
    assert r.status_code == 200, r.text
    d = r.json()
    assert d["paid_rolls"] == 3, d
    assert d["pt_spent"] == 300, d
    got = [x["prize_id"] for x in d["results"]]
    assert got == [ids["X"]] * 3, got


@pytest.mark.parametrize("path", ["roll", "test-roll"])
async def test_per_draw_include_haipos_uses_drawn_haipos(client, test_user_token, test_project, test_target, path):
    """配ポスも入れる決まりでも、配ポスの無料分を 1 回も引けなければその分は足さない。"""
    h, pid, tid = H(test_user_token), test_project.id, test_target.id
    base, ids = await _set_up(client, h, pid, 3)
    await _activate(client, h, base, free_roll_count=5, pity_enabled=True, pity_rules=[
        {"type": "per_draw", "index": 0, "draw_count": 4, "minimum_count": 1, "prize_ids": [ids["S"]],
         "include_haipos": True}])
    r = await client.post(f"{base}/{path}?detail=rolls", json={"target_id": tid, "count": 3, "haipos": True}, headers=h)
    assert r.status_code == 200, r.text
    d = r.json()
    assert d["paid_rolls"] == 3 and d["haipos_rolls"] == 0, d
    got = [x["prize_id"] for x in d["results"]]
    assert got == [ids["X"]] * 3, got


@pytest.mark.parametrize("path", ["roll", "test-roll"])
async def test_per_draw_still_applies_when_fully_drawn(client, test_user_token, test_project, test_target, path):
    """在庫が足りて頼んだ分を全部引けた回には、今まで通り効く（配ポスの無料分も引けた分を足す）。"""
    h, pid, tid = H(test_user_token), test_project.id, test_target.id
    base, ids = await _set_up(client, h, pid, 100)
    await _activate(client, h, base, free_roll_count=2, pity_enabled=True, pity_rules=[
        {"type": "per_draw", "index": 0, "draw_count": 4, "minimum_count": 1, "prize_ids": [ids["S"]],
         "include_haipos": True}])
    r = await client.post(f"{base}/{path}?detail=rolls", json={"target_id": tid, "count": 2, "haipos": True}, headers=h)
    assert r.status_code == 200, r.text
    d = r.json()
    assert d["paid_rolls"] == 2 and d["haipos_rolls"] == 2, d
    got = [x["prize_id"] for x in d["results"]]
    assert got.count(ids["S"]) == 1, got
