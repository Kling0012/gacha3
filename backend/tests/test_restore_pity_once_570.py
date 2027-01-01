"""#570: 取り消した引きを「戻す」と 1 回きりの天井（累計◯連で 1 個・残り全部確定）が 2 回分になる時は、戻すを断る。"""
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


async def _total_count_set(client, token, pid):
    return await _setup(client, token, pid, rules=lambda rare, **k: [
        {"type": "total_count", "index": 0, "total_count": 10, "quantity": 1, "prize_ids": [rare["id"]]}])


async def test_restore_refused_when_total_count_pity_granted_again(client, test_user_token, test_project, test_target):
    pid, tid = test_project.id, test_target.id
    base, h, _ = await _total_count_set(client, test_user_token, pid)
    a = await _roll(client, base, h, tid, 10)
    assert _pity(a) == 1
    assert (await client.post(f"/api/projects/{pid}/draws/d{a['draw_id']}/void", headers=h)).status_code == 200
    b = await _roll(client, base, h, tid, 10)
    assert _pity(b) == 1  # 累計が 0 から 10 に戻るので、もう一度出る（ここまでは正しい）
    r = await client.post(f"/api/projects/{pid}/draws/d{a['draw_id']}/restore", headers=h)
    assert r.status_code == 409, r.text
    assert "天井" in r.json()["detail"]
    d = (await client.get(f"/api/projects/{pid}/draws/d{a['draw_id']}", headers=h)).json()
    assert d["voided"] is True


async def test_restore_refused_for_pity_count_granted_again(client, test_user_token, test_project, test_target):
    pid, tid = test_project.id, test_target.id
    base, h, ids = await _setup(client, test_user_token, pid)
    assert (await client.patch(base, json={"pity_enabled": True, "pity_count": 3}, headers=h)).status_code == 200
    a = await _roll(client, base, h, tid, 3)
    assert (await client.post(f"/api/projects/{pid}/draws/d{a['draw_id']}/void", headers=h)).status_code == 200
    await _roll(client, base, h, tid, 3)
    r = await client.post(f"/api/projects/{pid}/draws/d{a['draw_id']}/restore", headers=h)
    assert r.status_code == 409, r.text
    assert "残り全部確定" in r.json()["detail"]


async def test_restore_allowed_without_redraw(client, test_user_token, test_project, test_target):
    pid, tid = test_project.id, test_target.id
    base, h, _ = await _total_count_set(client, test_user_token, pid)
    a = await _roll(client, base, h, tid, 10)
    assert (await client.post(f"/api/projects/{pid}/draws/d{a['draw_id']}/void", headers=h)).status_code == 200
    r = await client.post(f"/api/projects/{pid}/draws/d{a['draw_id']}/restore", headers=h)
    assert r.status_code == 200, r.text


async def test_restore_allowed_when_redraw_did_not_reach_pity(client, test_user_token, test_project, test_target):
    pid, tid = test_project.id, test_target.id
    base, h, _ = await _total_count_set(client, test_user_token, pid)
    a = await _roll(client, base, h, tid, 10)
    assert (await client.post(f"/api/projects/{pid}/draws/d{a['draw_id']}/void", headers=h)).status_code == 200
    b = await _roll(client, base, h, tid, 5)
    assert _pity(b) == 0
    r = await client.post(f"/api/projects/{pid}/draws/d{a['draw_id']}/restore", headers=h)
    assert r.status_code == 200, r.text
    # 戻した後の累計は 15。もう一度 10 を越えないので、次の引きで天井は出ない
    c = await _roll(client, base, h, tid, 5)
    assert _pity(c) == 0


async def test_restore_allowed_for_draw_without_one_time_pity(client, test_user_token, test_project, test_target):
    """1 回きりの天井を出していない引き（累計 5 連）は、後で別の引きが天井を出していても戻せる。"""
    pid, tid = test_project.id, test_target.id
    base, h, _ = await _total_count_set(client, test_user_token, pid)
    a = await _roll(client, base, h, tid, 5)
    assert (await client.post(f"/api/projects/{pid}/draws/d{a['draw_id']}/void", headers=h)).status_code == 200
    b = await _roll(client, base, h, tid, 10)
    assert _pity(b) == 1
    r = await client.post(f"/api/projects/{pid}/draws/d{a['draw_id']}/restore", headers=h)
    assert r.status_code == 200, r.text
