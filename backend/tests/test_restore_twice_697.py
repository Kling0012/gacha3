"""#697: 1 回きりの天井を出した 2 つの引きを両方取り消してから順に戻すと、天井が 2 回分になる。
戻す時の確かめ（#570）は「その引きを引いた時に取り消してあった引き」を取り消し・戻すの記録から数える。"""
import pytest

from tests.test_p0_integration import _setup


@pytest.fixture(autouse=True)
def no_rate_limit(monkeypatch):
    from app.middleware import rate_limit as rl

    async def _allow(*a, **k):
        return None
    monkeypatch.setattr(rl, "check_rate_limit", _allow)


def _pity(d):
    return sum(1 for r in d["results"] if r.get("is_pity"))


async def _roll(client, base, h, tid, n):
    r = await client.post(f"{base}/roll?detail=rolls", json={"target_id": tid, "count": n}, headers=h)
    assert r.status_code == 200, r.text
    return r.json()


async def _act(client, pid, h, draw_id, action):
    return await client.post(f"/api/projects/{pid}/draws/d{draw_id}/{action}", headers=h)


async def _two_pity_draws_both_voided(client, token, pid, tid):
    base, h, _ = await _setup(client, token, pid, rules=lambda rare, **k: [
        {"type": "total_count", "index": 0, "total_count": 10, "quantity": 1, "prize_ids": [rare["id"]]}])
    a = await _roll(client, base, h, tid, 10)
    assert _pity(a) == 1
    assert (await _act(client, pid, h, a["draw_id"], "void")).status_code == 200
    b = await _roll(client, base, h, tid, 10)
    assert _pity(b) == 1  # 累計が 0 から 10 になるので、もう一度出る（ここまでは正しい）
    assert (await _act(client, pid, h, b["draw_id"], "void")).status_code == 200
    return h, a["draw_id"], b["draw_id"]


async def test_restore_second_refused_after_restoring_first(client, test_user_token, test_project, test_target):
    pid, tid = test_project.id, test_target.id
    h, a, b = await _two_pity_draws_both_voided(client, test_user_token, pid, tid)
    assert (await _act(client, pid, h, a, "restore")).status_code == 200  # 天井は 1 回分だけ
    r = await _act(client, pid, h, b, "restore")
    assert r.status_code == 409, r.text
    assert "累計 10 連" in r.json()["detail"]
    d = (await client.get(f"/api/projects/{pid}/draws/d{b}", headers=h)).json()
    assert d["voided"] is True


async def test_restore_first_refused_after_restoring_second(client, test_user_token, test_project, test_target):
    pid, tid = test_project.id, test_target.id
    h, a, b = await _two_pity_draws_both_voided(client, test_user_token, pid, tid)
    assert (await _act(client, pid, h, b, "restore")).status_code == 200
    r = await _act(client, pid, h, a, "restore")
    assert r.status_code == 409, r.text
    assert "累計 10 連" in r.json()["detail"]


async def test_restore_again_after_void_restore_void_cycle(client, test_user_token, test_project, test_target):
    """取り消して戻して、また取り消した引きを戻す（ほかに天井を出した引きが無い）のは通る。"""
    pid, tid = test_project.id, test_target.id
    base, h, _ = await _setup(client, test_user_token, pid, rules=lambda rare, **k: [
        {"type": "total_count", "index": 0, "total_count": 10, "quantity": 1, "prize_ids": [rare["id"]]}])
    a = (await _roll(client, base, h, tid, 10))["draw_id"]
    for action in ("void", "restore", "void", "restore"):
        assert (await _act(client, pid, h, a, action)).status_code == 200, action
