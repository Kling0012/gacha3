"""1 回に引ける連数の上限を外す（利用者 2026-11-22 13:55「1000 の上限を無くして、1 万を一回で」）。"""
import time

from sqlalchemy import func, select

from app.models.gacha import GachaRoll
from app.services.pt import convert_pt_to_rolls, cost_for_rolls
from tests.test_p0_integration import _setup


def test_pt_has_no_cap_and_matches_plain_table():
    assert convert_pt_to_rolls(100_010, 10, []) == (10_001, 100_010, 0)
    assert convert_pt_to_rolls(10_000_000, 1, [])[0] == 10_000_000
    b = [{"rolls": 11, "pt": 3000}, {"rolls": 7, "pt": 1950}]
    cost = [0]
    for r in range(1, 3001):
        cost.append(min([cost[r - 1] + 300] + [cost[r - x["rolls"]] + x["pt"] for x in b if x["rolls"] <= r]))
    for r in range(1, 3001, 7):
        assert cost_for_rolls(r, 300, b) == cost[r]
    for pt in (300, 1950, 3000, 123_456):
        best = max(r for r in range(3001) if cost[r] <= pt)
        assert convert_pt_to_rolls(pt, 300, [{"bundle_count": x["rolls"], "bundle_price": x["pt"]} for x in b]) == (best, cost[best], pt - cost[best])


async def test_roll_10000_in_one_request(client, test_user_token, test_project, test_target, db_session):
    base, h, _ = await _setup(client, test_user_token, test_project.id, pt_per_roll=300, bundle=(11, 3000))
    t0 = time.perf_counter()
    r = await client.post(f"{base}/roll?detail=rolls", json={"target_id": test_target.id, "count": 10_000}, headers=h)
    took = time.perf_counter() - t0
    assert r.status_code == 200, r.text[:300]
    d = r.json()
    assert d["total_rolls"] == 10_000 and len(d["results"]) == 10_000
    assert d["pt_spent"] == cost_for_rolls(10_000, 300, [{"rolls": 11, "pt": 3000}]) == 909 * 3000 + 300
    from app.services import roll_store
    n = await roll_store.count_rolls(db_session, lambda L: L.c.target_id == test_target.id)
    assert n == 10_000
    print(f"10000 rolls took {took:.2f}s")
    # pt で回しても 1000 を超えられる
    r = await client.post(f"{base}/roll?detail=rolls", json={"target_id": test_target.id, "pt": 330_000}, headers=h)
    assert r.status_code == 200 and r.json()["total_rolls"] == 1210
    # 試しも上限なし
    r = await client.post(f"{base}/test-roll?detail=rolls", json={"target_id": test_target.id, "count": 2000}, headers=h)
    assert r.status_code == 200 and r.json()["total_rolls"] == 2000
