"""#381 ピックアップ・#382 コンプの対象。
ピックアップは同じ等級の中で配り直す（等級の合計は変わらない）。表示と抽選は probability_service の同じ値を使う。
コンプの対象は確率に効かないので、引いた後も変えられる。"""
import random
from collections import Counter
from decimal import Decimal
from pathlib import Path
from types import SimpleNamespace

import pytest
import sqlalchemy as sa

from app.services import gacha_engine
from app.services.probability_service import calculate_prize_probabilities


@pytest.fixture(autouse=True)
def no_rate_limit(monkeypatch):
    from app.middleware import rate_limit as rl

    async def _allow(*a, **k):
        return None
    monkeypatch.setattr(rl, "check_rate_limit", _allow)


def H(tok):
    return {"Authorization": f"Bearer {tok}"}


async def _set(client, h, pid, mode="weight", draw="repeatable", tags=None):
    body = {"name": "PU", "draw_mode": draw, "probability_mode": mode}
    if tags is not None:
        body["tags"] = tags
    r = await client.post(f"/api/projects/{pid}/gacha-sets", json=body, headers=h)
    assert r.status_code == 201, r.text
    sid = r.json()["id"]
    tags = {t["name"]: t["id"] for t in (await client.get(f"/api/projects/{pid}/tags?gacha_set_id={sid}", headers=h)).json()["items"]}
    return f"/api/projects/{pid}/gacha-sets/{sid}", tags


async def _prize(client, h, pid, base, name, weight, tag_id=None, is_lose=False):
    body = {"name": name, "weight": weight, "tag_id": tag_id, "is_lose": is_lose}
    if not is_lose:
        body["file_id"] = (await client.post(f"/api/projects/{pid}/files/text", json={"label": name, "content": name}, headers=h)).json()["id"]
    r = await client.post(f"{base}/prizes", json=body, headers=h)
    assert r.status_code in (200, 201), r.text
    return r.json()["id"]


def _probs(set_json):
    return {p["id"]: p["calculated_probability"] for p in set_json["prizes"]}


def test_no_pickup_keeps_exact_weights_and_pity_pick(monkeypatch):
    """ピックアップが無ければ、配り直しの値も天井の名指しの重みも今と同じ整数のまま。"""
    gs = SimpleNamespace(is_fixed_probability=False, pickup_rate=300)
    ps = [SimpleNamespace(id=i, tag_id=t, weight=w, is_lose=False, is_pickup=False) for i, (t, w) in enumerate([(1, 7), (1, 3), (None, 90)])]
    assert calculate_prize_probabilities(gs, ps, {}) == {0: Decimal("0.07"), 1: Decimal("0.03"), 2: Decimal("0.9")}
    seen = []
    monkeypatch.setattr(gacha_engine.random, "choices", lambda c, weights=None: seen.append(weights) or [c[0]])
    gacha_engine._pick(ps)
    assert seen == [[7, 3, 90]]


def test_pity_named_pick_uses_pickup_factor(monkeypatch):
    """天井の名指しの選びは w·f。"""
    ps = [SimpleNamespace(id=1, weight=10, is_lose=False, is_pickup=True), SimpleNamespace(id=2, weight=10, is_lose=False, is_pickup=False)]
    seen = []
    monkeypatch.setattr(gacha_engine.random, "choices", lambda c, weights=None: seen.append(weights) or [c[0]])
    gacha_engine._pick(ps, 500)
    assert seen == [[50, 10]]


def test_exhaustible_recomputes_on_available_prizes():
    """引切型は今引ける景品で配り直す: ピックアップの景品が出た後は、残りは元の重みの比。"""
    gs = SimpleNamespace(is_fixed_probability=False, pickup_rate=200)
    ps = [SimpleNamespace(id=1, tag_id=1, weight=10, is_lose=False, is_pickup=True),
          SimpleNamespace(id=2, tag_id=1, weight=10, is_lose=False, is_pickup=False),
          SimpleNamespace(id=3, tag_id=1, weight=30, is_lose=False, is_pickup=False)]
    full = calculate_prize_probabilities(gs, ps, {})
    assert full[1] == pytest.approx(Decimal(1) / 3) and full[2] == pytest.approx(Decimal(1) / 6)
    left = calculate_prize_probabilities(gs, ps, {}, [2, 3])
    assert left == {2: Decimal("0.25"), 3: Decimal("0.75")}


async def test_weight_pickup_raises_within_tier_and_keeps_tier_total(client, test_user_token, test_project):
    h, pid = H(test_user_token), test_project.id
    base, tags = await _set(client, h, pid, tags=[{"name": "SSR", "sort_order": 2}, {"name": "N", "sort_order": 1}])
    a = await _prize(client, h, pid, base, "a", 10, tags["SSR"])
    b = await _prize(client, h, pid, base, "b", 10, tags["SSR"])
    c = await _prize(client, h, pid, base, "c", 80, tags["N"])
    before = _probs((await client.get(base, headers=h)).json())
    r = await client.patch(f"{base}/prizes/{a}", json={"is_pickup": True}, headers=h)
    assert r.status_code == 200 and r.json()["is_pickup"] is True
    after = _probs((await client.get(base, headers=h)).json())
    assert after[a] + after[b] == pytest.approx(before[a] + before[b])
    assert after[a] / after[b] == pytest.approx(2.0)  # 既定の倍率は 2 倍
    assert after[c] == pytest.approx(before[c])


async def test_fixed_pickup_splits_tier_probability_by_rate(client, test_user_token, test_project):
    h, pid = H(test_user_token), test_project.id
    base, tags = await _set(client, h, pid, mode="fixed", tags=[{"name": "SSR", "probability": 10, "sort_order": 2}, {"name": "N", "probability": 90, "sort_order": 1}])
    a = await _prize(client, h, pid, base, "a", 1, tags["SSR"])
    b = await _prize(client, h, pid, base, "b", 1, tags["SSR"])
    c = await _prize(client, h, pid, base, "c", 1, tags["N"])
    assert (await client.patch(base, json={"pickup_rate": 300}, headers=h)).json()["pickup_rate"] == 300
    assert (await client.patch(f"{base}/prizes/{a}", json={"is_pickup": True}, headers=h)).status_code == 200
    got = _probs((await client.get(base, headers=h)).json())
    assert got[a] == pytest.approx(7.5) and got[b] == pytest.approx(2.5) and got[c] == pytest.approx(90)


async def test_roll_ratio_matches_shown_rates(client, test_user_token, test_project, test_target):
    """抽選の比率（固定の乱数、2 万回）が表示の確率と合う。"""
    h, pid = H(test_user_token), test_project.id
    base, tags = await _set(client, h, pid, tags=[{"name": "SSR", "sort_order": 2}, {"name": "N", "sort_order": 1}])
    a = await _prize(client, h, pid, base, "a", 10, tags["SSR"])
    b = await _prize(client, h, pid, base, "b", 10, tags["SSR"])
    c = await _prize(client, h, pid, base, "c", 80, tags["N"])
    assert (await client.patch(base, json={"pickup_rate": 500}, headers=h)).status_code == 200
    assert (await client.patch(f"{base}/prizes/{a}", json={"is_pickup": True}, headers=h)).status_code == 200
    shown = _probs((await client.get(base, headers=h)).json())
    assert (await client.post(f"{base}/activate", headers=h)).status_code == 200
    random.seed(381)
    d = (await client.post(f"{base}/roll?detail=rolls", json={"target_id": test_target.id, "count": 20_000}, headers=h)).json()
    got = Counter(r["prize_id"] for r in d["results"])
    for pid_ in (a, b, c):
        assert abs(got[pid_] / 20_000 * 100 - shown[pid_]) < 1.0, (pid_, got[pid_], shown[pid_])


async def test_pickup_refused_after_rolls_and_on_lose(client, test_user_token, test_project, test_target):
    """抽選済みでは is_pickup・pickup_rate の変更を断る（400）。ハズレに is_pickup は 400。倍率は 4 つだけ（422）。"""
    h, pid = H(test_user_token), test_project.id
    base, _ = await _set(client, h, pid)
    a = await _prize(client, h, pid, base, "a", 10)
    lose = await _prize(client, h, pid, base, "はずれ", 10, is_lose=True)
    assert (await client.patch(f"{base}/prizes/{lose}", json={"is_pickup": True}, headers=h)).status_code == 400
    assert (await client.patch(base, json={"pickup_rate": 250}, headers=h)).status_code == 422
    assert (await client.post(f"{base}/activate", headers=h)).status_code == 200
    assert (await client.post(f"{base}/roll", json={"target_id": test_target.id, "count": 1}, headers=h)).status_code == 200
    assert (await client.patch(f"{base}/prizes/{a}", json={"is_pickup": True}, headers=h)).status_code == 400
    assert (await client.patch(base, json={"pickup_rate": 300}, headers=h)).status_code == 400


async def test_pickup_prize_turned_lose_drops_pickup(client, test_user_token, test_project):
    """ピックアップの景品をハズレに変えると、ピックアップは外れる（断らない）。"""
    h, pid = H(test_user_token), test_project.id
    base, _ = await _set(client, h, pid)
    a = await _prize(client, h, pid, base, "a", 10)
    assert (await client.patch(f"{base}/prizes/{a}", json={"is_pickup": True}, headers=h)).status_code == 200
    r = await client.patch(f"{base}/prizes/{a}", json={"is_lose": True}, headers=h)
    assert r.status_code == 200 and r.json()["is_lose"] is True and r.json()["is_pickup"] is False


async def test_comp_gives_only_eligible_and_can_change_after_rolls(client, test_user_token, test_project, test_target):
    """comp_eligible=false の景品はコンプで渡らない。抽選済みでも comp_eligible は変えられ、過去の記録は変わらない。"""
    h, pid = H(test_user_token), test_project.id
    base, _ = await _set(client, h, pid)
    a = await _prize(client, h, pid, base, "a", 10)
    b = await _prize(client, h, pid, base, "b", 10)
    c = await _prize(client, h, pid, base, "c", 10)
    assert (await client.patch(base, json={"completion_pt": 9000}, headers=h)).status_code == 200
    assert (await client.patch(f"{base}/prizes/{b}", json={"comp_eligible": False}, headers=h)).status_code == 200
    assert (await client.post(f"{base}/activate", headers=h)).status_code == 200
    d = (await client.post(f"{base}/roll?detail=rolls", json={"target_id": test_target.id, "comp": True}, headers=h)).json()
    assert sorted(r["prize_id"] for r in d["results"]) == sorted([a, c])
    r = await client.patch(f"{base}/prizes/{b}", json={"comp_eligible": True}, headers=h)
    assert r.status_code == 200 and r.json()["comp_eligible"] is True


def test_migration_s2_prize_flags_adds_and_drops_columns():
    """migration s2_prize_flags_001（revision ID で引く）: 列を足し、既定は今まで通り。戻すと消える。"""
    from alembic.config import Config
    from alembic.migration import MigrationContext
    from alembic.operations import Operations
    from alembic.script import ScriptDirectory

    backend = Path(__file__).resolve().parents[1]
    cfg = Config(str(backend / "alembic.ini"))
    cfg.set_main_option("script_location", str(backend / "alembic"))
    revs = {r.revision: r for r in ScriptDirectory.from_config(cfg).walk_revisions()}
    assert "s2_prize_flags_001" in revs
    mig = revs["s2_prize_flags_001"].module
    eng = sa.create_engine("sqlite://")
    with eng.begin() as c:
        c.exec_driver_sql("CREATE TABLE gacha_sets (id INTEGER PRIMARY KEY)")
        c.exec_driver_sql("CREATE TABLE gacha_prizes (id INTEGER PRIMARY KEY, gacha_set_id INTEGER)")
        c.exec_driver_sql("INSERT INTO gacha_sets (id) VALUES (1)")
        c.exec_driver_sql("INSERT INTO gacha_prizes (id, gacha_set_id) VALUES (2, 1)")
        with Operations.context(MigrationContext.configure(c)):
            mig.upgrade()
        assert tuple(c.exec_driver_sql("SELECT is_pickup, comp_eligible FROM gacha_prizes").one()) == (0, 1)
        assert c.exec_driver_sql("SELECT pickup_rate FROM gacha_sets").scalar() == 200
    with eng.begin() as c:
        with Operations.context(MigrationContext.configure(c)):
            mig.downgrade()
        assert "is_pickup" not in {x["name"] for x in sa.inspect(c).get_columns("gacha_prizes")}
        assert "pickup_rate" not in {x["name"] for x in sa.inspect(c).get_columns("gacha_sets")}
