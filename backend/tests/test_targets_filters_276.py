"""#276: 参加者の絞り込み「リアグ（在庫を数える景品）が当たった人」。一覧の各人に stock_prize_count（在庫を数える景品の当たりの個数）。
取り消した回は数えない（roll_store.lines）。pt の残高は名簿（/api/listeners の pt_balance）で既に出ている。"""
import pytest

from tests.test_draw_edit_a1 import _setup


@pytest.fixture(autouse=True)
def no_rate_limit(monkeypatch):
    from app.middleware import rate_limit as rl

    async def _allow(*a, **k):
        return None
    monkeypatch.setattr(rl, "check_rate_limit", _allow)


async def test_stock_prize_count(client, db_session, test_user_token, test_project, test_target, test_target2):
    h = {"Authorization": f"Bearer {test_user_token}"}
    pid, t1, t2 = test_project.id, test_target.id, test_target2.id
    sid, base, ids = await _setup(client, h, pid)
    # 在庫を数えるリアグのガチャ（当たりは必ず在庫つき）と、デジタルのガチャ（在庫なし）
    r = (await client.post(f"/api/projects/{pid}/gacha-sets", json={"name": "リアグ", "probability_mode": "weight"}, headers=h)).json()
    rbase = f"/api/projects/{pid}/gacha-sets/{r['id']}"
    f = (await client.post(f"/api/projects/{pid}/files/text", json={"label": "アクスタ", "content": "アクスタ", "stock_quantity": 50}, headers=h)).json()
    await client.post(f"{rbase}/prizes", json={"name": "アクスタ", "weight": 1, "file_id": f["id"]}, headers=h)
    assert (await client.post(f"{rbase}/activate", headers=h)).status_code == 200
    a = (await client.post(f"{rbase}/roll", json={"target_id": t1, "count": 3}, headers=h)).json()
    await client.post(f"{base}/roll", json={"target_id": t2, "count": 5}, headers=h)
    items = {t["id"]: t for t in (await client.get(f"/api/projects/{pid}/targets", headers=h)).json()["items"]}
    assert items[t1]["stock_prize_count"] == 3 and items[t2]["stock_prize_count"] == 0
    # 取り消すと数えない
    await client.post(f"/api/projects/{pid}/draws/d{a['draw_id']}/void", headers=h)
    items = {t["id"]: t for t in (await client.get(f"/api/projects/{pid}/targets", headers=h)).json()["items"]}
    assert items[t1]["stock_prize_count"] == 0
