"""#124: 同じ設定・同じ乱数列なら、端末（frontend/src/domain/draw.ts）とサーバーで天井の発動回が同じ。
対応表は frontend/tests/fixtures/pity-parity.json（端末の試験と同じ物）。乱数は試験の中だけ差し替える。"""
import json
import random
from itertools import cycle
from pathlib import Path

import pytest

from app.services import gacha_engine

CASES = json.loads((Path(__file__).resolve().parents[2] / "frontend/tests/fixtures/pity-parity.json").read_text(encoding="utf-8"))["cases"]


@pytest.fixture(autouse=True)
def no_rate_limit(monkeypatch):
    from app.middleware import rate_limit as rl

    async def _allow(*a, **k):
        return None
    monkeypatch.setattr(rl, "check_rate_limit", _allow)


def _use_rng(monkeypatch, seq):
    """乱数を rng の列の繰り返しにする。重み付きの選び方は端末の pickWeighted と同じ（並び順に重みを引いて 0 未満で決まる）。"""
    nxt = cycle(seq).__next__
    monkeypatch.setattr(random, "random", nxt)

    def pick(cands, weights):
        total = sum(max(0, w) for w in weights)
        if total <= 0:
            return cands[int(nxt() * len(cands))]
        x = nxt() * total
        for c, w in zip(cands, weights):
            x -= max(0, w)
            if x < 0:
                return c
        return cands[-1]
    monkeypatch.setattr(gacha_engine.random, "choices", lambda cands, weights=None, k=1: [pick(cands, weights or [1] * len(cands))])
    monkeypatch.setattr(gacha_engine.random, "choice", lambda cands: pick(cands, [0] * len(cands)))


def _rule(r, index, ids):
    out = {"type": r["type"], "index": index, "quantity": r["quantity"], "prize_ids": [ids[r["prize"]]]}
    if r["type"] == "per_draw":
        out.update(draw_count=r["n"], minimum_count=r["quantity"])
    elif r["type"] == "every_n":
        out["every_n"] = r["n"]
    elif r["type"] == "total_count":
        out["total_count"] = r["n"]
    else:
        out["n"] = r["n"]
    return out


@pytest.mark.parametrize("case", CASES, ids=[c["name"] for c in CASES])
async def test_same_pity_rolls_as_frontend(case, client, test_user_token, test_project, test_target, monkeypatch):
    h = {"Authorization": f"Bearer {test_user_token}"}
    pid = test_project.id
    s = (await client.post(f"/api/projects/{pid}/gacha-sets", json={"name": case["name"][:50], "draw_mode": "repeatable", "probability_mode": "weight"}, headers=h)).json()
    base = f"/api/projects/{pid}/gacha-sets/{s['id']}"
    ids = {}
    for p in case["prizes"]:
        f = (await client.post(f"/api/projects/{pid}/files/text", json={"label": p["id"], "content": p["id"]}, headers=h)).json()
        r = await client.post(f"{base}/prizes", json={"name": p["id"], "weight": p["weight"], "file_id": f["id"]}, headers=h)
        assert r.status_code in (200, 201), r.text
        ids[p["id"]] = r.json()["id"]
    patch = {"pity_enabled": bool(case["pity_count"] or case["rules"])}
    if case["pity_count"]:
        patch["pity_count"] = case["pity_count"]
    if case["rules"]:
        patch["pity_rules"] = [_rule(r, i, ids) for i, r in enumerate(case["rules"])]
    if case["haipos"]:
        patch["free_roll_count"] = case["haipos"]
    assert (await client.patch(base, json=patch, headers=h)).status_code == 200
    assert (await client.post(f"{base}/activate", headers=h)).status_code == 200

    _use_rng(monkeypatch, case["rng"])
    got = []
    for step in case["steps"]:
        body = {"target_id": test_target.id, "count": step["count"]}
        if step.get("haipos"):
            body["haipos"] = True
        r = await client.post(f"{base}/roll?detail=rolls", json=body, headers=h)
        assert r.status_code == 200, r.text
        res = r.json()
        fired = sorted(x["pity_rule_index"] for x in res["results"] if x["is_pity"] and x.get("pity_rule_index") is not None)
        got.append({"fired": fired, "all": bool(res["is_pity"])})
    assert got == case["expect"]
