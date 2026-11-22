"""リアグの発注原価・利益率（B-6、2026-11-22）。

確かめること:
- 原価を 1 つも入れていない配信者のダッシュボードには cost が出ない（null）。
- 出た個数 × 原価（原価を入れた景品だけ）、率が空なら原価だけ、率があれば売上・利益・利益率。
- 同じ記録を古い形（1 連 1 行）に置き換えても同じ数。取り消した回は数えない（新しい形・古い形の両方）。
- 原価・率は持ち主だけが変えられ、負の値は拒む。既存の行は空のまま。
"""
import pytest
from sqlalchemy import select

from app.models.gacha import GachaDraw
from app.services import roll_store
from tests.test_compact_draws_20261122 import to_legacy


@pytest.fixture(autouse=True)
def no_rate_limit(monkeypatch):
    from app.middleware import rate_limit as rl

    async def _allow(*a, **k):
        return None
    monkeypatch.setattr(rl, "check_rate_limit", _allow)


def _h(token):
    return {"Authorization": f"Bearer {token}"}


async def _setup(client, h, pid):
    s = (await client.post(f"/api/projects/{pid}/gacha-sets", json={"name": "原価", "draw_mode": "repeatable", "probability_mode": "weight", "pt_per_roll": 100}, headers=h)).json()
    base = f"/api/projects/{pid}/gacha-sets/{s['id']}"
    ids = {}
    for name in ("A", "B", "C"):
        f = (await client.post(f"/api/projects/{pid}/files/text", json={"label": name, "content": name}, headers=h)).json()
        ids[name] = (await client.post(f"{base}/prizes", json={"name": name, "weight": 1, "file_id": f["id"]}, headers=h)).json()["id"]
        ids["f" + name] = f["id"]
    lose = await client.post(f"{base}/prizes", json={"name": "ハズレ", "weight": 1, "is_lose": True, "lose_message": "また"}, headers=h)
    assert lose.status_code in (200, 201), lose.text
    assert (await client.post(f"{base}/activate", headers=h)).status_code == 200
    return base, ids


async def _cost(client, h, pid):
    return (await client.get(f"/api/projects/{pid}/dashboard", headers=h)).json()["cost"]


async def _expected(db, tid, price):
    """roll_store から景品ごとの個数を取り、原価を掛ける（取り消した回は rolls_for が外す）。"""
    rolls = await roll_store.rolls_for(db, target_id=tid)
    return sum(price.get(r.gacha_prize_id, 0) for r in rolls)


async def test_cost_profit_new_and_old_form(client, db_session, test_user_token, test_project, test_target):
    h, pid, tid = _h(test_user_token), test_project.id, test_target.id
    base, ids = await _setup(client, h, pid)
    await client.post(f"{base}/roll", json={"target_id": tid, "count": 7}, headers=h)
    r2 = (await client.post(f"{base}/roll", json={"target_id": tid, "count": 5}, headers=h)).json()
    assert await _cost(client, h, pid) is None  # 原価を入れていない間は何も出ない

    assert (await client.patch(f"/api/files/{ids['fA']}/cost", json={"cost_yen": 300}, headers=h)).json()["cost_yen"] == 300
    assert (await client.patch(f"/api/projects/{pid}/files/{ids['fB']}/cost", json={"cost_yen": 0}, headers=h)).status_code == 200
    price = {ids["A"]: 300, ids["B"]: 0}  # C は入れていない、ハズレはファイルが無い
    exp = await _expected(db_session, tid, price)
    c = await _cost(client, h, pid)
    assert c == {"cost_yen": exp, "pt_yen_rate": None, "sales_yen": None, "profit_yen": None, "margin": None}

    assert (await client.patch("/api/me/pt-yen-rate", json={"pt_yen_rate": "1.25"}, headers=h)).json() == {"pt_yen_rate": 1.25}
    c = await _cost(client, h, pid)
    sales = 1200 * 125 // 100  # 12 連 × 100pt × 1.25 円
    assert (c["cost_yen"], c["sales_yen"], c["profit_yen"]) == (exp, sales, sales - exp)
    assert c["margin"] == round((sales - exp) / sales, 4)

    # 取り消した回は数えない
    assert (await client.post(f"/api/projects/{pid}/draws/d{r2['draw_id']}/void", headers=h)).status_code == 200
    exp_v = await _expected(db_session, tid, price)
    c = await _cost(client, h, pid)
    assert (c["cost_yen"], c["sales_yen"]) == (exp_v, 875)  # 7 連 × 100pt × 1.25

    # 古い形に置き換えても同じ。古い形でも取り消した回は数えない
    await to_legacy(db_session)
    assert await _cost(client, h, pid) == c
    assert (await client.post(f"/api/projects/{pid}/draws/d{r2['draw_id']}/restore", headers=h)).status_code == 200
    c = await _cost(client, h, pid)
    assert (c["cost_yen"], c["sales_yen"]) == (exp, sales)
    first = (await db_session.scalars(select(GachaDraw.id).where(GachaDraw.id != r2["draw_id"]))).first()
    assert (await client.post(f"/api/projects/{pid}/draws/d{first}/void", headers=h)).status_code == 200
    c = await _cost(client, h, pid)
    assert (c["cost_yen"], c["sales_yen"]) == (await _expected(db_session, tid, price), 625)  # 5 連 × 100pt × 1.25

    # 率を空に戻すと原価だけ
    await client.patch("/api/me/pt-yen-rate", json={"pt_yen_rate": None}, headers=h)
    assert (await _cost(client, h, pid))["sales_yen"] is None


async def test_no_cost_until_set_and_validation(client, test_user_token, test_other_user_token, test_project):
    h, pid = _h(test_user_token), test_project.id
    f = (await client.post("/api/files/text", json={"label": "x", "content": "x"}, headers=h)).json()
    assert f["cost_yen"] is None  # 既存・新しい行は空のまま
    assert (await client.get(f"/api/projects/{pid}/dashboard", headers=h)).json()["cost"] is None
    assert (await client.patch(f"/api/files/{f['id']}/cost", json={"cost_yen": -1}, headers=h)).status_code == 422
    assert (await client.patch("/api/me/pt-yen-rate", json={"pt_yen_rate": 0}, headers=h)).status_code == 422
    assert (await client.patch(f"/api/files/{f['id']}/cost", json={"cost_yen": 10}, headers=_h(test_other_user_token))).status_code == 404
    assert (await client.patch(f"/api/projects/{pid}/files/{f['id']}/cost", json={"cost_yen": 10}, headers=_h(test_other_user_token))).status_code == 403
    # 回していなくても原価を入れれば行が出る（0 円）
    assert (await client.patch(f"/api/files/{f['id']}/cost", json={"cost_yen": 10}, headers=h)).status_code == 200
    assert (await client.get(f"/api/projects/{pid}/dashboard", headers=h)).json()["cost"]["cost_yen"] == 0
    assert (await client.patch(f"/api/files/{f['id']}/cost", json={"cost_yen": None}, headers=h)).json()["cost_yen"] is None
    assert (await client.get(f"/api/projects/{pid}/dashboard", headers=h)).json()["cost"] is None
