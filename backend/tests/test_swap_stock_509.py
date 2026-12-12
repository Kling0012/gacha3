"""確定枠で置き換えて渡さなかった景品の在庫は戻す（#509）。"""
import pytest

from app.models.file import File
from tests.test_pity_paid_124 import H, _activate, _gacha


@pytest.fixture(autouse=True)
def no_rate_limit(monkeypatch):
    from app.middleware import rate_limit as rl

    async def _allow(*a, **k):
        return None
    monkeypatch.setattr(rl, "check_rate_limit", _allow)


async def _stock_of(db_session, fid):
    db_session.expire_all()
    return (await db_session.get(File, fid)).stock_quantity


async def test_per_draw_swap_returns_stock(client, db_session, test_user_token, test_project, test_target):
    h = H(test_user_token)
    sid, base, ids = await _gacha(client, h, test_project.id, [("A", 1), ("B", 0)], pt_per_roll=100)
    (await db_session.get(File, ids["fA"])).stock_quantity = 10
    await db_session.commit()
    await _activate(client, h, base, pity_enabled=True, pity_rules=[
        {"type": "per_draw", "index": 0, "draw_count": 3, "minimum_count": 1, "prize_ids": [ids["B"]]}])
    r = await client.post(f"{base}/roll?detail=rolls", json={"target_id": test_target.id, "count": 3}, headers=h)
    assert r.status_code == 200, r.text
    got_a = [x["prize_id"] for x in r.json()["results"]].count(ids["A"])
    assert got_a == 2
    assert await _stock_of(db_session, ids["fA"]) == 8


async def test_without_swap_stock_unchanged(client, db_session, test_user_token, test_project, test_target):
    h = H(test_user_token)
    sid, base, ids = await _gacha(client, h, test_project.id, [("A", 1)], pt_per_roll=100)
    (await db_session.get(File, ids["fA"])).stock_quantity = 10
    await db_session.commit()
    await _activate(client, h, base)
    r = await client.post(f"{base}/roll", json={"target_id": test_target.id, "count": 3}, headers=h)
    assert r.status_code == 200, r.text
    assert await _stock_of(db_session, ids["fA"]) == 7
