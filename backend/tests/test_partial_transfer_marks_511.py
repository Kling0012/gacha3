"""景品を指定して移す時、天井のおまけ・配ポス・コンプの印をそのまま持って行く（#511）。"""
import pytest

from app.services import roll_store
from tests.test_pity_paid_124 import H, _activate, _gacha


@pytest.fixture(autouse=True)
def no_rate_limit(monkeypatch):
    from app.middleware import rate_limit as rl

    async def _allow(*a, **k):
        return None
    monkeypatch.setattr(rl, "check_rate_limit", _allow)


async def test_pity_bonus_rows_stay_unpaid_after_transfer(client, db_session, test_user_token, test_project, test_target, test_target2):
    h = H(test_user_token)
    pid, t1, t2 = test_project.id, test_target.id, test_target2.id
    sid, base, ids = await _gacha(client, h, pid, [("A", 1), ("B", 0)], pt_per_roll=100)
    await _activate(client, h, base, pity_enabled=True, pity_rules=[
        {"type": "every_n", "index": 0, "every_n": 1, "quantity": 1, "prize_ids": [ids["B"]]}])
    r = (await client.post(f"{base}/roll?detail=rolls", json={"target_id": t1, "count": 3}, headers=h)).json()
    assert [x["prize_id"] for x in r["results"]].count(ids["B"]) == 3
    rr = await client.post(f"/api/projects/{pid}/draws/d{r['draw_id']}/transfer",
                           json={"target_id": t2, "prize_id": ids["B"], "count": 3}, headers=h)
    assert rr.status_code == 200, rr.text
    assert await roll_store.count_paid(db_session, sid, t2) == 0
    assert await roll_store.count_paid(db_session, sid, t1) == 3


async def test_paid_rows_move_as_paid(client, db_session, test_user_token, test_project, test_target, test_target2):
    h = H(test_user_token)
    pid, t1, t2 = test_project.id, test_target.id, test_target2.id
    sid, base, ids = await _gacha(client, h, pid, [("A", 1)], pt_per_roll=100)
    await _activate(client, h, base)
    r = (await client.post(f"{base}/roll", json={"target_id": t1, "count": 3}, headers=h)).json()
    rr = await client.post(f"/api/projects/{pid}/draws/d{r['draw_id']}/transfer",
                           json={"target_id": t2, "prize_id": ids["A"], "count": 1}, headers=h)
    assert rr.status_code == 200, rr.text
    assert (await roll_store.count_paid(db_session, sid, t1), await roll_store.count_paid(db_session, sid, t2)) == (2, 1)
