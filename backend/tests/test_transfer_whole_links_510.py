"""引きごと移す時、残高の消費・配ポスの使用・天井の権利も移す先へ付け替える（#510）。"""
import pytest
from sqlalchemy import select

from app.models.gacha import GachaDraw
from tests.test_pity_paid_124 import H, _activate, _gacha


@pytest.fixture(autouse=True)
def no_rate_limit(monkeypatch):
    from app.middleware import rate_limit as rl

    async def _allow(*a, **k):
        return None
    monkeypatch.setattr(rl, "check_rate_limit", _allow)


async def _member(client, h, pid, name, pt=None):
    t = (await client.post(f"/api/projects/{pid}/targets", json={"name": name}, headers=h)).json()
    if pt is not None:
        assert (await client.post(f"/api/listeners/{t['listener_id']}/pt-entries", json={"pt": pt}, headers=h)).status_code in (200, 201)
    return t


async def _balance(client, h, lid):
    return (await client.get(f"/api/listeners/{lid}", headers=h)).json()["pt_balance"]


async def test_balance_moves_with_whole_draw(client, db_session, test_user_token, test_project):
    h = H(test_user_token)
    pid = test_project.id
    sid, base, ids = await _gacha(client, h, pid, [("A", 1)], pt_per_roll=100)
    await _activate(client, h, base)
    a, b = await _member(client, h, pid, "a", 500), await _member(client, h, pid, "b", 500)
    r = (await client.post(f"{base}/roll", json={"target_id": a["id"], "count": 3, "use_balance": True}, headers=h)).json()
    assert r["balance_used"] == 300
    rr = await client.post(f"/api/projects/{pid}/draws/d{r['draw_id']}/transfer", json={"target_id": b["id"]}, headers=h)
    assert rr.status_code == 200, rr.text
    assert (await _balance(client, h, a["listener_id"]), await _balance(client, h, b["listener_id"])) == (500, 200)


async def test_haipos_use_moves_with_whole_draw(client, db_session, test_user_token, test_project, test_target, test_target2):
    h = H(test_user_token)
    pid = test_project.id
    sid, base, ids = await _gacha(client, h, pid, [("A", 1)], pt_per_roll=100, free_roll_count=2)
    await _activate(client, h, base)
    r = await client.post(f"{base}/roll", json={"target_id": test_target.id, "count": 1, "haipos": True}, headers=h)
    assert r.status_code == 200, r.text
    rr = await client.post(f"/api/projects/{pid}/draws/d{r.json()['draw_id']}/transfer", json={"target_id": test_target2.id}, headers=h)
    assert rr.status_code == 200, rr.text
    a = await client.post(f"{base}/roll", json={"target_id": test_target.id, "count": 1, "haipos": True}, headers=h)
    b = await client.post(f"{base}/roll", json={"target_id": test_target2.id, "count": 1, "haipos": True}, headers=h)
    assert (a.status_code, b.status_code) == (200, 409)


async def test_refused_when_destination_already_used_haipos(client, db_session, test_user_token, test_project, test_target, test_target2):
    h = H(test_user_token)
    pid, t1 = test_project.id, test_target.id
    sid, base, ids = await _gacha(client, h, pid, [("A", 1)], pt_per_roll=100, free_roll_count=2)
    await _activate(client, h, base)
    r1 = (await client.post(f"{base}/roll", json={"target_id": t1, "count": 1, "haipos": True}, headers=h)).json()
    assert (await client.post(f"{base}/roll", json={"target_id": test_target2.id, "count": 1, "haipos": True}, headers=h)).status_code == 200
    rr = await client.post(f"/api/projects/{pid}/draws/d{r1['draw_id']}/transfer", json={"target_id": test_target2.id}, headers=h)
    assert rr.status_code == 409
    db_session.expire_all()
    assert await db_session.scalar(select(GachaDraw.target_id).where(GachaDraw.id == r1["draw_id"])) == t1


async def test_partial_transfer_keeps_balance_on_source(client, db_session, test_user_token, test_project):
    h = H(test_user_token)
    pid = test_project.id
    sid, base, ids = await _gacha(client, h, pid, [("A", 1)], pt_per_roll=100)
    await _activate(client, h, base)
    a, b = await _member(client, h, pid, "a", 500), await _member(client, h, pid, "b", 500)
    r = (await client.post(f"{base}/roll", json={"target_id": a["id"], "count": 3, "use_balance": True}, headers=h)).json()
    rr = await client.post(f"/api/projects/{pid}/draws/d{r['draw_id']}/transfer",
                           json={"target_id": b["id"], "prize_id": ids["A"], "count": 1}, headers=h)
    assert rr.status_code == 200, rr.text
    assert (await _balance(client, h, a["listener_id"]), await _balance(client, h, b["listener_id"])) == (200, 500)
