"""#275: 景品の表示順（w2_prize_order_001）。

gacha_prizes.sort_order（NULL＝今の並び）。そのガチャに並び順が 1 つでもあれば（並び順の無い物は最後, 並び順,
重みの大きい順, id）、無ければ今のまま（重みの大きい順）。抽選前も抽選済みも並べ替えられる。
抽選の処理が使う並び（GachaSet.prizes）は変えないので、同じ乱数なら同じ景品が出る。
"""
import random
from pathlib import Path

import pytest
import sqlalchemy as sa

H = lambda t: {"Authorization": f"Bearer {t}"}  # noqa: E731


@pytest.fixture(autouse=True)
def no_rate_limit(monkeypatch):
    from app.middleware import rate_limit as rl

    async def _allow(*a, **k):
        return None
    monkeypatch.setattr(rl, "check_rate_limit", _allow)


async def _set(client, h, pid, weights=(("A", 3), ("B", 2), ("C", 1))):
    s = (await client.post(f"/api/projects/{pid}/gacha-sets", json={"name": "並び", "draw_mode": "repeatable", "probability_mode": "weight", "show_rates": True}, headers=h)).json()
    base = f"/api/projects/{pid}/gacha-sets/{s['id']}"
    ids = {n: (await client.post(f"{base}/prizes", json={"name": n, "weight": w}, headers=h)).json()["id"] for n, w in weights}
    assert (await client.post(f"{base}/activate", headers=h)).status_code == 200
    return base, ids


async def _names(client, h, base):
    return [p["name"] for p in (await client.get(base, headers=h)).json()["prizes"]]


async def test_reorder_after_draw_shows_new_order_on_run_receive_and_rates(client, test_user_token, test_project, test_target):
    h, tok = H(test_user_token), test_target.dl_token
    base, ids = await _set(client, h, test_project.id)
    random.seed(1)
    assert (await client.post(f"{base}/roll", json={"target_id": test_target.id, "count": 30}, headers=h)).status_code == 200
    assert await _names(client, h, base) == ["A", "B", "C"]  # 並び順が無ければ今のまま（重みの大きい順）

    r = await client.put(f"{base}/prizes/order", json={"ids": [ids["C"], ids["A"], ids["B"]]}, headers=h)
    assert r.status_code == 200 and [p["name"] for p in r.json()["prizes"]] == ["C", "A", "B"], r.text
    assert await _names(client, h, base) == ["C", "A", "B"]
    listed = (await client.get(f"/api/projects/{test_project.id}/gacha-sets", headers=h)).json()["items"]
    assert [p["name"] for p in listed[0]["prizes"]] == ["C", "A", "B"]
    page = (await client.get(f"/api/dl/{tok}")).json()
    assert [p["name"] for p in page["rates"][0]["prizes"]] == ["C", "A", "B"]
    assert [x["original_name"] for x in page["pending_entries"]] == ["C", "A", "B"]


async def test_prizes_without_order_go_last(client, test_user_token, test_project):
    """並べ替えた後に追加した景品（並び順なし）は、重みが大きくても最後。"""
    h = H(test_user_token)
    base, ids = await _set(client, h, test_project.id, (("A", 3), ("B", 2)))
    assert (await client.put(f"{base}/prizes/order", json={"ids": [ids["B"], ids["A"]]}, headers=h)).status_code == 200
    assert (await client.post(f"{base}/prizes", json={"name": "D", "weight": 9}, headers=h)).status_code == 201
    assert await _names(client, h, base) == ["B", "A", "D"]


async def test_reorder_keeps_draw_results(client, test_user_token, test_project, test_target):
    """表示順を変えても、同じ乱数なら同じ景品が出る（抽選の並びは重みの大きい順のまま）。"""
    h = H(test_user_token)
    base, ids = await _set(client, h, test_project.id)

    async def draw():
        random.seed(7)
        r = await client.post(f"{base}/test-roll?detail=rolls", json={"target_id": test_target.id, "count": 40}, headers=h)
        assert r.status_code == 200, r.text
        return [x["prize_id"] for x in r.json()["results"]]

    before = await draw()
    assert (await client.put(f"{base}/prizes/order", json={"ids": [ids["C"], ids["B"], ids["A"]]}, headers=h)).status_code == 200
    assert await draw() == before


async def test_reorder_rejects_missing_or_repeated_ids(client, test_user_token, test_project):
    h = H(test_user_token)
    base, ids = await _set(client, h, test_project.id)
    for bad in ([ids["A"], ids["B"]], [ids["A"], ids["B"], ids["C"], ids["C"]]):
        r = await client.put(f"{base}/prizes/order", json={"ids": bad}, headers=h)
        assert r.status_code == 422, (bad, r.text)
    assert await _names(client, h, base) == ["A", "B", "C"]


async def test_reorder_rejects_other_sets_prize(client, test_user_token, test_project):
    h = H(test_user_token)
    base, ids = await _set(client, h, test_project.id)
    _, other = await _set(client, h, test_project.id, (("X", 1),))
    r = await client.put(f"{base}/prizes/order", json={"ids": [ids["A"], ids["B"], ids["C"], other["X"]]}, headers=h)
    assert r.status_code == 404, r.text
    assert await _names(client, h, base) == ["A", "B", "C"]


async def test_reorder_rejects_other_users_set(client, test_user_token, test_other_user_token, test_project):
    h = H(test_user_token)
    base, ids = await _set(client, h, test_project.id)
    r = await client.put(f"{base}/prizes/order", json={"ids": [ids["C"], ids["B"], ids["A"]]}, headers=H(test_other_user_token))
    assert r.status_code in (403, 404), r.text
    assert await _names(client, h, base) == ["A", "B", "C"]


def test_migration_by_revision():
    """migration w2_prize_order_001（revision ID で引く）: NULL の列を足し、今ある行は NULL。戻すと消える。"""
    from alembic.config import Config
    from alembic.migration import MigrationContext
    from alembic.operations import Operations
    from alembic.script import ScriptDirectory

    backend = Path(__file__).resolve().parents[1]
    cfg = Config(str(backend / "alembic.ini"))
    cfg.set_main_option("script_location", str(backend / "alembic"))
    mig = ScriptDirectory.from_config(cfg).get_revision("w2_prize_order_001").module
    eng = sa.create_engine("sqlite://")
    with eng.begin() as c:
        c.exec_driver_sql("CREATE TABLE gacha_prizes (id INTEGER PRIMARY KEY, name VARCHAR(255) NOT NULL, weight INTEGER NOT NULL)")
        c.exec_driver_sql("INSERT INTO gacha_prizes (id, name, weight) VALUES (1, 'A', 3)")
        with Operations.context(MigrationContext.configure(c)):
            mig.upgrade()
        cols = {col["name"]: col["nullable"] for col in sa.inspect(c).get_columns("gacha_prizes")}
        assert cols["sort_order"] is True
        assert c.exec_driver_sql("SELECT sort_order FROM gacha_prizes").scalar_one() is None
    with eng.begin() as c:
        with Operations.context(MigrationContext.configure(c)):
            mig.downgrade()
        assert "sort_order" not in {col["name"] for col in sa.inspect(c).get_columns("gacha_prizes")}
        assert c.exec_driver_sql("SELECT name FROM gacha_prizes").scalar_one() == "A"
