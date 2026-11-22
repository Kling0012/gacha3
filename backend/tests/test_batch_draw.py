"""抽選をまとめて引く（2026-11-22 軽量化）。分布は 1 連ずつと同じ、在庫・引切型・重み 0 の決まりも同じ。"""
import random
from decimal import Decimal
from types import SimpleNamespace

from app.services.probability_service import weighted_random_select, weighted_random_select_many
from tests.test_p0_integration import _setup


def _prizes(ws):
    return [SimpleNamespace(id=i + 1, weight=w) for i, w in enumerate(ws)]


def test_many_matches_one_by_one_with_same_seed():
    ps = _prizes([60, 25, 10, 5])
    probs = {p.id: Decimal(p.weight) / Decimal(100) for p in ps}
    random.seed(7)
    one = [weighted_random_select(ps, probs).id for _ in range(5000)]
    random.seed(7)
    many = [p.id for p in weighted_random_select_many(ps, probs, 5000)]
    assert one == many


def test_many_distribution_and_shortfall():
    ps = _prizes([60, 25, 10, 5])
    probs = {p.id: Decimal(p.weight) / Decimal(100) for p in ps}
    random.seed(1)
    got = [p.id for p in weighted_random_select_many(ps, probs, 200_000)]
    for p in ps:
        share = got.count(p.id) / len(got)
        assert abs(share - p.weight / 100) < 0.005, (p.id, share)
    # 合計が 1 に満たない分は weighted_random_select と同じく最後の景品
    half = {1: Decimal("0.5")}
    random.seed(3)
    picked = [p.id for p in weighted_random_select_many(_prizes([1, 1]), half, 2000)]
    assert 0.45 < picked.count(2) / 2000 < 0.55
    assert weighted_random_select_many(ps, probs, 0) == []


async def test_stock_exhaustible_weight0_with_batches(client, test_user_token, test_project, test_target):
    h = {"Authorization": f"Bearer {test_user_token}"}
    pid = test_project.id

    async def text(label, stock=None):
        f = (await client.post(f"/api/projects/{pid}/files/text", json={"label": label, "content": label}, headers=h)).json()
        if stock is not None:
            r = await client.patch(f"/api/projects/{pid}/files/{f['id']}/stock", json={"stock_quantity": stock}, headers=h)
            assert r.status_code == 200, r.text
        return f["id"]

    # 繰り返し: 在庫 3 の景品は 3 回まで、重み 0 は出ない、残りは在庫なし
    s = (await client.post(f"/api/projects/{pid}/gacha-sets", json={"name": "在庫", "draw_mode": "repeatable", "probability_mode": "weight"}, headers=h)).json()
    base = f"/api/projects/{pid}/gacha-sets/{s['id']}"
    a = (await client.post(f"{base}/prizes", json={"name": "限定", "weight": 1000, "file_id": await text("限定", 3)}, headers=h)).json()
    b = (await client.post(f"{base}/prizes", json={"name": "ふつう", "weight": 1, "file_id": await text("ふつう")}, headers=h)).json()
    z = (await client.post(f"{base}/prizes", json={"name": "出ない", "weight": 0, "file_id": await text("出ない")}, headers=h)).json()
    assert (await client.post(f"{base}/activate", headers=h)).status_code == 200
    d = (await client.post(f"{base}/roll?detail=rolls", json={"target_id": test_target.id, "count": 500}, headers=h)).json()
    ids = [r["prize_id"] for r in d["results"]]
    assert len(ids) == 500 and ids.count(a["id"]) == 3 and z["id"] not in ids and ids.count(b["id"]) == 497

    # 引切型（対象者ごと）: 10 個を 10 連で全部 1 回ずつ
    s = (await client.post(f"/api/projects/{pid}/gacha-sets", json={"name": "引切", "draw_mode": "exhaustible_target", "probability_mode": "weight"}, headers=h)).json()
    base = f"/api/projects/{pid}/gacha-sets/{s['id']}"
    made = [(await client.post(f"{base}/prizes", json={"name": f"p{i}", "weight": 1 + i, "file_id": await text(f"p{i}")}, headers=h)).json()["id"] for i in range(10)]
    assert (await client.post(f"{base}/activate", headers=h)).status_code == 200
    d = (await client.post(f"{base}/roll?detail=rolls", json={"target_id": test_target.id, "count": 10}, headers=h)).json()
    assert sorted(r["prize_id"] for r in d["results"]) == sorted(made)
    r = await client.post(f"{base}/roll?detail=rolls", json={"target_id": test_target.id, "count": 1}, headers=h)
    assert r.status_code == 400 and "0 回" in r.json()["detail"]  # 今までどおり、引き切ったら止まる


async def test_10000_weight_30_prizes_counts(client, test_user_token, test_project, test_target):
    base, h, ids = await _setup(client, test_user_token, test_project.id, pt_per_roll=300, bundle=(11, 3000), weights=(99, 1))
    d = (await client.post(f"{base}/roll?detail=rolls", json={"target_id": test_target.id, "count": 10_000}, headers=h)).json()
    rare = sum(1 for r in d["results"] if r["prize_id"] == ids["rare"]["id"])
    assert d["total_rolls"] == 10_000 and 40 < rare < 170  # 1% ± 余裕
    assert [r["roll_number"] for r in d["results"]][:3] == [1, 2, 3]
