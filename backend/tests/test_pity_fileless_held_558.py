"""#558: 天井の決まり（n 連ごと・確定枠）で渡したファイルの無い景品を、同じ回の「残り全部確定」がもう一度渡さない。"""
import pytest

from tests.test_pity_paid_124 import H, _activate, _gacha


@pytest.fixture(autouse=True)
def no_rate_limit(monkeypatch):
    from app.middleware import rate_limit as rl

    async def _allow(*a, **k):
        return None
    monkeypatch.setattr(rl, "check_rate_limit", _allow)


async def _roll(client, h, base, path, tid):
    r = await client.post(f"{base}/{path}?detail=rolls", json={"target_id": tid, "count": 1}, headers=h)
    assert r.status_code == 200, r.text
    return [x["prize_id"] for x in r.json()["results"]]


@pytest.mark.parametrize("path", ["roll", "test-roll"])
async def test_every_n_fileless_not_given_again_by_pity_count(client, test_user_token, test_project, test_target, path):
    """n 連ごとのおまけで渡したファイルの無い X は、残り全部確定で 2 個目にならない（結果は A と X）。"""
    h, pid, tid = H(test_user_token), test_project.id, test_target.id
    _, base, ids = await _gacha(client, h, pid, [("A", 1), ("X", 0, None)])
    await _activate(client, h, base, pity_enabled=True, pity_count=1, pity_rules=[
        {"type": "every_n", "index": 0, "every_n": 1, "quantity": 1, "prize_ids": [ids["X"]]}])
    got = await _roll(client, h, base, path, tid)
    assert sorted(got) == sorted([ids["A"], ids["X"]]), got


@pytest.mark.parametrize("path", ["roll", "test-roll"])
async def test_per_draw_fileless_swap_in_not_given_again_by_pity_count(client, test_user_token, test_project, test_target, path):
    """確定枠で入れたファイルの無い X も同じ（結果は X と A を 1 個ずつ）。"""
    h, pid, tid = H(test_user_token), test_project.id, test_target.id
    _, base, ids = await _gacha(client, h, pid, [("A", 1), ("X", 0, None)])
    await _activate(client, h, base, pity_enabled=True, pity_count=1, pity_rules=[
        {"type": "per_draw", "index": 0, "draw_count": 1, "minimum_count": 1, "prize_ids": [ids["X"]]}])
    got = await _roll(client, h, base, path, tid)
    assert sorted(got) == sorted([ids["A"], ids["X"]]), got
