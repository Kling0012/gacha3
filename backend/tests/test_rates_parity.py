"""排出率の目安（B-4）: 画面の計算（frontend/src/domain/rateSim.ts の baseRates）と同じ表から、サーバーの確率が同じに出る。"""
import json
from pathlib import Path
from types import SimpleNamespace

import pytest

from app.services.probability_service import calculate_prize_probabilities

CASES = json.loads((Path(__file__).resolve().parents[2] / "frontend/tests/fixtures/rates.json").read_text(encoding="utf-8"))["cases"]


@pytest.mark.parametrize("case", CASES, ids=[c["name"] for c in CASES])
def test_same_rates_as_frontend(case):
    gs = SimpleNamespace(is_fixed_probability=case["mode"] == "fixed", pickup_rate=case.get("pickup_rate", 200))
    prizes = [SimpleNamespace(id=p["id"], tag_id=p["tag"], weight=p["weight"], name=f"p{p['id']}", is_lose=p.get("lose", False), is_pickup=p.get("pickup", False))
              for p in case["prizes"]]
    tags = {int(k): SimpleNamespace(id=int(k), name=f"t{k}", probability=v) for k, v in case["tags"].items()}
    got = calculate_prize_probabilities(gs, prizes, tags)
    for pid, want in case["expected"].items():
        assert float(got.get(int(pid), 0)) == pytest.approx(want, abs=1e-9), pid
