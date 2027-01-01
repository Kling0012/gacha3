"""#700: 景品を指定して回の景品を全部ほかのメンバーへ移すのは、個数直しで 0 個にする時（#582）と同じく断る。
中身の無い回を残さない（交換で渡した回なら、空の回を取り消すと権利が交換待ちに戻り景品が 2 つになる）。"""
import pytest
from sqlalchemy import select

from app.models.gacha import GachaDraw
from tests.test_p0_integration import _setup


@pytest.fixture(autouse=True)
def no_rate_limit(monkeypatch):
    from app.middleware import rate_limit as rl

    async def _allow(*a, **k):
        return None
    monkeypatch.setattr(rl, "check_rate_limit", _allow)


async def test_transfer_all_items_of_choice_delivery_refused(client, test_user_token, test_project, test_target, db_session):
    pid, tid = test_project.id, test_target.id
    base, h, ids = await _setup(client, test_user_token, pid, rules=lambda **k: [
        {"type": "every_n", "index": 0, "every_n": 10, "quantity": 1, "reward": "choice"}])
    other = (await client.post(f"/api/projects/{pid}/targets", json={"name": "ほか"}, headers=h)).json()
    assert (await client.post(f"{base}/roll", json={"target_id": tid, "count": 10}, headers=h)).json()["pity_pending"] == 1
    g = (await client.get(f"{base}/pity-grants?status=pending", headers=h)).json()["items"][0]
    assert (await client.post(f"{base}/pity-grants/{g['id']}/choose", json={"prize_id": ids["rare"]["id"]}, headers=h)).status_code == 200
    db_session.expire_all()
    delivery = await db_session.scalar(select(GachaDraw.id).where(GachaDraw.kind == "pity", GachaDraw.target_id == tid))

    r = await client.post(f"/api/projects/{pid}/draws/d{delivery}/transfer",
                          json={"target_id": other["id"], "prize_id": ids["rare"]["id"], "count": 1}, headers=h)
    assert r.status_code == 400, r.text
    assert "この回の全部" in r.json()["detail"] and "取り消す" in r.json()["detail"]
    d = (await client.get(f"/api/projects/{pid}/draws/d{delivery}", headers=h)).json()
    assert d["rolls"] == 1 and d["target_id"] == tid  # 何も変わっていない
    # 引きごと移すのはできる
    r = await client.post(f"/api/projects/{pid}/draws/d{delivery}/transfer", json={"target_id": other["id"]}, headers=h)
    assert r.status_code == 200, r.text


async def test_transfer_part_of_draw_still_allowed(client, test_user_token, test_project, test_target):
    pid, tid = test_project.id, test_target.id
    base, h, ids = await _setup(client, test_user_token, pid)
    other = (await client.post(f"/api/projects/{pid}/targets", json={"name": "ほか"}, headers=h)).json()
    r = await client.post(f"{base}/roll", json={"target_id": tid, "count": 3}, headers=h)
    assert r.status_code == 200, r.text
    draw_id = r.json()["draw_id"]
    d = (await client.get(f"/api/projects/{pid}/draws/d{draw_id}", headers=h)).json()
    item = d["items"][0]
    n = item["count"] if item["count"] < 3 else 2
    r = await client.post(f"/api/projects/{pid}/draws/d{draw_id}/transfer",
                          json={"target_id": other["id"], "prize_id": item["prize_id"], "count": n}, headers=h)
    assert r.status_code == 200, r.text
    d = (await client.get(f"/api/projects/{pid}/draws/d{draw_id}", headers=h)).json()
    assert d["rolls"] == 3 - n
