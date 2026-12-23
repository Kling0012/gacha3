"""Tests for incremental two-level Fenwick exhaustible sampling, set-based probability filtering,
and cooperative event-loop yielding during large exhaustible draws."""
from collections import Counter
from decimal import Decimal
import random
import time
from types import SimpleNamespace

import pytest

from app.models.gacha import DrawMode, GachaPrize, GachaSet, GachaSetStatus, ProbabilityMode
from app.services import gacha_engine
from app.services.probability_service import (
    ExhaustiblePrizeSampler,
    PICKUP_RATES,
    calculate_prize_probabilities,
)


def _assert_probs_equal(actual: dict, expected: dict, tol: Decimal = Decimal("1e-12")) -> None:
    assert set(actual.keys()) == set(expected.keys())
    for pid, exp in expected.items():
        assert abs(actual[pid] - exp) <= tol, (pid, actual[pid], exp)


@pytest.mark.parametrize("pickup_rate", PICKUP_RATES)
def test_sampler_exact_distribution_parity_weight_mode(pickup_rate):
    """Incremental sampler matches calculate_prize_probabilities at every removal step in weight mode."""
    gs = SimpleNamespace(is_fixed_probability=False, pickup_rate=pickup_rate)
    prizes = [
        SimpleNamespace(id=1, tag_id=1, weight=10, is_lose=False, is_pickup=True),
        SimpleNamespace(id=2, tag_id=1, weight=20, is_lose=False, is_pickup=False),
        SimpleNamespace(id=3, tag_id=1, weight=15, is_lose=False, is_pickup=True),
        SimpleNamespace(id=4, tag_id=2, weight=30, is_lose=False, is_pickup=False),
        SimpleNamespace(id=5, tag_id=2, weight=10, is_lose=False, is_pickup=True),
        SimpleNamespace(id=6, tag_id=None, weight=25, is_lose=False, is_pickup=True),
        SimpleNamespace(id=7, tag_id=None, weight=25, is_lose=False, is_pickup=False),
        SimpleNamespace(id=8, tag_id=None, weight=40, is_lose=True, is_pickup=False),
        SimpleNamespace(id=9, tag_id=1, weight=12, is_lose=True, is_pickup=False),
        # Zero-weight prize must be excluded from normal sampling
        SimpleNamespace(id=10, tag_id=1, weight=0, is_lose=False, is_pickup=True),
    ]
    sampler = ExhaustiblePrizeSampler(gs, prizes, {})
    assert sampler.remaining_count == 9

    rng = random.Random(100 + pickup_rate)
    active_ids = {p.id for p in prizes if p.weight > 0}

    while active_ids:
        expected = calculate_prize_probabilities(gs, prizes, {}, list(active_ids))
        _assert_probs_equal(sampler.probabilities(), expected)

        picked = sampler.sample(rng=rng)
        assert picked.id in active_ids
        assert sampler.remove(picked.id) is True
        # Removal is idempotent
        assert sampler.remove(picked.id) is False
        active_ids.remove(picked.id)

    assert sampler.remaining_count == 0
    assert sampler.probabilities() == {}
    with pytest.raises(ValueError):
        sampler.sample(rng=rng)


@pytest.mark.parametrize("pickup_rate", PICKUP_RATES)
def test_sampler_exact_distribution_parity_fixed_mode(pickup_rate):
    """Incremental sampler matches calculate_prize_probabilities at every removal step in fixed mode,
    including full tag exhaustion renormalization and zero-probability exclusion."""
    gs = SimpleNamespace(is_fixed_probability=True, pickup_rate=pickup_rate)
    tags = {
        1: SimpleNamespace(id=1, name="SSR", probability=Decimal("5.50")),
        2: SimpleNamespace(id=2, name="SR", probability=Decimal("24.50")),
        3: SimpleNamespace(id=3, name="N", probability=Decimal("70.00")),
        4: SimpleNamespace(id=4, name="ZERO", probability=Decimal("0.00")),
    }
    prizes = [
        SimpleNamespace(id=1, tag_id=1, weight=0, is_lose=False, is_pickup=True),
        SimpleNamespace(id=2, tag_id=1, weight=0, is_lose=False, is_pickup=False),
        SimpleNamespace(id=3, tag_id=2, weight=1, is_lose=False, is_pickup=True),
        SimpleNamespace(id=4, tag_id=2, weight=1, is_lose=False, is_pickup=False),
        SimpleNamespace(id=5, tag_id=2, weight=1, is_lose=True, is_pickup=False),
        SimpleNamespace(id=6, tag_id=3, weight=1, is_lose=False, is_pickup=False),
        SimpleNamespace(id=7, tag_id=3, weight=1, is_lose=True, is_pickup=False),
        # Zero-probability tag and untagged prize must be excluded
        SimpleNamespace(id=8, tag_id=4, weight=1, is_lose=False, is_pickup=False),
        SimpleNamespace(id=9, tag_id=None, weight=1, is_lose=False, is_pickup=False),
    ]
    sampler = ExhaustiblePrizeSampler(gs, prizes, tags)
    assert sampler.remaining_count == 7

    rng = random.Random(200 + pickup_rate)
    active_ids = {1, 2, 3, 4, 5, 6, 7}

    while active_ids:
        expected = calculate_prize_probabilities(gs, prizes, tags, list(active_ids))
        expected = {pid: prob for pid, prob in expected.items() if prob > 0}
        _assert_probs_equal(sampler.probabilities(), expected)

        picked = sampler.sample(rng=rng)
        assert picked.id in active_ids
        assert sampler.remove(picked.id) is True
        active_ids.remove(picked.id)

    assert sampler.remaining_count == 0
    assert sampler.probabilities() == {}


def test_sampler_shared_file_stock_exhaustion_parity():
    """Removing all prizes linked to an exhausted file preserves exact parity with calculate_prize_probabilities."""
    gs = SimpleNamespace(is_fixed_probability=False, pickup_rate=300)
    prizes = [
        SimpleNamespace(id=1, tag_id=1, weight=10, is_lose=False, is_pickup=True, file_id=100),
        SimpleNamespace(id=2, tag_id=1, weight=20, is_lose=False, is_pickup=False, file_id=100),
        SimpleNamespace(id=3, tag_id=2, weight=30, is_lose=False, is_pickup=False, file_id=100),
        SimpleNamespace(id=4, tag_id=1, weight=40, is_lose=False, is_pickup=False, file_id=200),
        SimpleNamespace(id=5, tag_id=2, weight=50, is_lose=False, is_pickup=True, file_id=300),
    ]
    sampler = ExhaustiblePrizeSampler(gs, prizes, {})
    stock = {100: 1, 200: None, 300: 1}
    by_file = {100: [1, 2, 3], 200: [4], 300: [5]}
    active_ids = {1, 2, 3, 4, 5}

    # Draw prize 1 -> file 100 hits stock 0 -> prizes 1, 2, 3 are all removed
    sampler.remove(1)
    active_ids.discard(1)
    stock[100] -= 1
    if stock[100] == 0:
        for pid in by_file.pop(100, ()):
            sampler.remove(pid)
            active_ids.discard(pid)

    assert active_ids == {4, 5}
    assert sampler.remaining_count == 2
    expected = calculate_prize_probabilities(gs, prizes, {}, list(active_ids))
    _assert_probs_equal(sampler.probabilities(), expected)


@pytest.mark.parametrize("is_fixed", [False, True])
def test_sampler_statistical_distribution_matches_exact(is_fixed):
    """Repeated sampling without removal matches calculate_prize_probabilities statistically."""
    gs = SimpleNamespace(is_fixed_probability=is_fixed, pickup_rate=300)
    tags = {
        1: SimpleNamespace(id=1, name="SSR", probability=Decimal("20")),
        2: SimpleNamespace(id=2, name="N", probability=Decimal("80")),
    }
    prizes = [
        SimpleNamespace(id=1, tag_id=1, weight=10, is_lose=False, is_pickup=True),
        SimpleNamespace(id=2, tag_id=1, weight=10, is_lose=False, is_pickup=False),
        SimpleNamespace(id=3, tag_id=2, weight=40, is_lose=False, is_pickup=False),
        SimpleNamespace(id=4, tag_id=2, weight=40, is_lose=False, is_pickup=False),
    ]
    expected = calculate_prize_probabilities(gs, prizes, tags)
    sampler = ExhaustiblePrizeSampler(gs, prizes, tags)
    rng = random.Random(42)
    trials = 40_000
    counts = Counter(sampler.sample(rng=rng).id for _ in range(trials))
    for pid, exp_prob in expected.items():
        observed = counts[pid] / trials
        assert abs(observed - float(exp_prob)) < 0.01, (pid, observed, float(exp_prob))


async def test_exhaustible_shared_file_stock_roll_endpoint(client, test_user_token, test_project, test_target):
    """End-to-end exhaustible roll removes sibling prizes sharing an exhausted stock-1 file."""
    h = {"Authorization": f"Bearer {test_user_token}"}
    pid = test_project.id

    async def make_file(label, stock=None):
        f = (await client.post(f"/api/projects/{pid}/files/text", json={"label": label, "content": label}, headers=h)).json()
        if stock is not None:
            r = await client.patch(f"/api/projects/{pid}/files/{f['id']}/stock", json={"stock_quantity": stock}, headers=h)
            assert r.status_code == 200, r.text
        return f["id"]

    shared_fid = await make_file("shared_limited", stock=1)
    unlimited_fid = await make_file("unlimited")

    s = (await client.post(
        f"/api/projects/{pid}/gacha-sets",
        json={"name": "SharedStockExhaustible", "draw_mode": "exhaustible_set", "probability_mode": "weight"},
        headers=h,
    )).json()
    base = f"/api/projects/{pid}/gacha-sets/{s['id']}"
    p1 = (await client.post(f"{base}/prizes", json={"name": "S1", "weight": 1000, "file_id": shared_fid}, headers=h)).json()["id"]
    p2 = (await client.post(f"{base}/prizes", json={"name": "S2", "weight": 1000, "file_id": shared_fid}, headers=h)).json()["id"]
    p3 = (await client.post(f"{base}/prizes", json={"name": "U1", "weight": 1, "file_id": unlimited_fid}, headers=h)).json()["id"]
    assert (await client.post(f"{base}/activate", headers=h)).status_code == 200

    # Asking for 3 rolls in a set with 3 prizes where 2 share a stock-1 file yields at most 2 rolls:
    # one of {p1, p2} and p3 (never both p1 and p2).
    r = await client.post(f"{base}/roll?detail=rolls", json={"target_id": test_target.id, "count": 3}, headers=h)
    assert r.status_code == 200, r.text
    body = r.json()
    drawn_ids = [row["prize_id"] for row in body["results"]]
    assert len(drawn_ids) == 2
    assert p3 in drawn_ids
    assert sum(1 for x in drawn_ids if x in (p1, p2)) == 1


async def test_exhaustible_large_roll_yields_to_event_loop(
    client, test_user_token, test_project, test_target, db_session, monkeypatch
):
    """Regression test modeled on test_busy_503.py: large exhaustible draws yield via _yield_loop."""
    calls = []
    real = gacha_engine._yield_loop

    async def counting():
        calls.append(1)
        await real()

    monkeypatch.setattr(gacha_engine, "_yield_loop", counting)

    gs = GachaSet(
        project_id=test_project.id,
        name="LargeExhaustibleYield",
        draw_mode=DrawMode.EXHAUSTIBLE_TARGET.value,
        probability_mode=ProbabilityMode.WEIGHT.value,
        status=GachaSetStatus.ACTIVE.value,
    )
    db_session.add(gs)
    await db_session.flush()
    n_prizes = gacha_engine._YIELD_EVERY * 2 + 50
    db_session.add_all([
        GachaPrize(
            gacha_set_id=gs.id,
            name=f"P{idx}",
            weight=(idx % 5) + 1,
            is_lose=True,
        )
        for idx in range(n_prizes)
    ])
    await db_session.commit()

    h = {"Authorization": f"Bearer {test_user_token}"}
    r = await client.post(
        f"/api/projects/{test_project.id}/gacha-sets/{gs.id}/roll",
        json={"target_id": test_target.id, "count": n_prizes},
        headers=h,
    )
    assert r.status_code == 200, r.text
    assert r.json()["total_rolls"] == n_prizes
    assert len(calls) >= 2  # yielded at _YIELD_EVERY and 2 * _YIELD_EVERY


def test_exhaustible_scaling_o_p_log_p_and_linear_prob_filter():
    """Verify calculate_prize_probabilities runs in O(P) and full exhaustible draws scale in O(P log P),
    failing if cubic recomputation returns (baseline at commit cb85c0f: 10.39ms / 161.19ms / 1401.71ms)."""
    timings_draw = {}
    timings_prob = {}
    for P in (50, 200, 500):
        gs = SimpleNamespace(is_fixed_probability=False, pickup_rate=200)
        prizes = [
            SimpleNamespace(
                id=idx + 1,
                tag_id=(idx % 5) + 1,
                weight=(idx % 10) + 1,
                is_lose=(idx % 10 == 0),
                is_pickup=(idx % 7 == 0 and idx % 10 != 0),
            )
            for idx in range(P)
        ]
        all_ids = [p.id for p in prizes]

        t0 = time.perf_counter()
        probs = calculate_prize_probabilities(gs, prizes, {}, all_ids)
        timings_prob[P] = (time.perf_counter() - t0) * 1000
        assert len(probs) == P

        rng = random.Random(42)
        t1 = time.perf_counter()
        sampler = ExhaustiblePrizeSampler(gs, prizes, {})
        drawn = []
        for _ in range(P):
            picked = sampler.sample(rng=rng)
            sampler.remove(picked.id)
            drawn.append(picked.id)
        timings_draw[P] = (time.perf_counter() - t1) * 1000
        assert len(drawn) == P and len(set(drawn)) == P

    # Cubic baseline was 1401.71 ms at P=500; O(P log P) completes in a few milliseconds.
    assert timings_draw[500] < 150.0, f"Exhaustible P=500 draw too slow: {timings_draw}"
    # Scaling from P=50 to P=500 (10x): O(P log P) is ~15-20x; cubic O(P^3) is ~1000x.
    ratio = timings_draw[500] / max(timings_draw[50], 0.05)
    assert ratio < 50.0, f"Super-linear regression detected: {timings_draw} (ratio={ratio:.2f})"
    # Linear O(P) probability calculation at P=500 should also be very fast.
    assert timings_prob[500] < 50.0, f"calculate_prize_probabilities P=500 too slow: {timings_prob}"
