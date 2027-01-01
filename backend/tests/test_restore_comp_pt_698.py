"""#698: 戻す時の 1 回きりの天井の確かめ（#570）も、累計 pt の天井ではコンプの pt を数えない（引く時と同じ、#560）。"""
import pytest

from tests.test_pity_paid_124 import H, _activate, _gacha


@pytest.fixture(autouse=True)
def no_rate_limit(monkeypatch):
    from app.middleware import rate_limit as rl

    async def _allow(*a, **k):
        return None
    monkeypatch.setattr(rl, "check_rate_limit", _allow)


async def _roll(client, base, h, body):
    r = await client.post(f"{base}/roll?detail=rolls", json=body, headers=h)
    assert r.status_code == 200, r.text
    return r.json()


def _pity(d):
    return sum(1 for r in d["results"] if r.get("is_pity"))


async def _comp_then_total_pt(client, token, pid, tid):
    h = H(token)
    sid, base, ids = await _gacha(client, h, pid, [("X", 1), ("B", 0)], pt_per_roll=100, completion_pt=2000)
    await _activate(client, h, base, pity_enabled=True, pity_rules=[
        {"type": "total_pt", "index": 0, "n": 1000, "quantity": 1, "prize_ids": [ids["B"]]}])
    c = await _roll(client, base, h, {"target_id": tid, "comp": True})
    assert c["pt_spent"] == 2000
    a = await _roll(client, base, h, {"target_id": tid, "count": 10})  # 累計 pt 1000（コンプは数えない）
    assert _pity(a) == 1
    assert (await client.post(f"/api/projects/{pid}/draws/d{a['draw_id']}/void", headers=h)).status_code == 200
    return h, base, a["draw_id"]


async def test_restore_refused_after_comp_when_total_pt_pity_granted_again(client, test_user_token, test_project, test_target):
    pid, tid = test_project.id, test_target.id
    h, base, a = await _comp_then_total_pt(client, test_user_token, pid, tid)
    b = await _roll(client, base, h, {"target_id": tid, "count": 10})
    assert _pity(b) == 1  # 累計 pt が 0 から 1000 になるので、もう一度出る（ここまでは正しい）
    r = await client.post(f"/api/projects/{pid}/draws/d{a}/restore", headers=h)
    assert r.status_code == 409, r.text
    assert "累計 1000 pt" in r.json()["detail"]


async def test_restore_allowed_after_comp_without_redraw(client, test_user_token, test_project, test_target):
    pid, tid = test_project.id, test_target.id
    h, base, a = await _comp_then_total_pt(client, test_user_token, pid, tid)
    r = await client.post(f"/api/projects/{pid}/draws/d{a}/restore", headers=h)
    assert r.status_code == 200, r.text
