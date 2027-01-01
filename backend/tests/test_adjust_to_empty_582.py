"""#582 案 B: 個数直しで回の景品が 0 個になる時は断り、記録ごと取り消すよう案内する（中身の無い回を作らない）。"""
from sqlalchemy import select

from app.models.gacha import GachaDrawItem
from tests.test_p0_integration import _setup


async def test_adjust_last_prize_to_zero_is_refused(client, db_session, test_user_token, test_project, test_target):
    pid, tid = test_project.id, test_target.id
    base, h, ids = await _setup(client, test_user_token, pid, pt_per_roll=None, bundle=None, weights=(1, 0))
    r = (await client.post(f"{base}/roll", json={"target_id": tid, "count": 1}, headers=h)).json()
    did = r["draw_id"]
    res = await client.post(f"/api/projects/{pid}/draws/d{did}/adjust", json={"prize_id": ids["common"]["id"], "count": 0}, headers=h)
    assert res.status_code == 400, res.text
    assert "0 個" in res.json()["detail"] and "取り消す" in res.json()["detail"]
    d = (await client.get(f"/api/projects/{pid}/draws/d{did}", headers=h)).json()
    assert [(i["prize_id"], i["count"]) for i in d["items"]] == [(ids["common"]["id"], 1)]
    db_session.expire_all()
    assert (await db_session.execute(select(GachaDrawItem).where(GachaDrawItem.draw_id == did))).first() is not None


async def test_adjust_one_of_two_prizes_to_zero_still_works(client, test_user_token, test_project, test_target):
    pid, tid = test_project.id, test_target.id
    base, h, ids = await _setup(client, test_user_token, pid, pt_per_roll=None, bundle=None, weights=(1, 0))
    r = (await client.post(f"{base}/roll", json={"target_id": tid, "count": 1}, headers=h)).json()
    ref = f"d{r['draw_id']}"
    assert (await client.post(f"/api/projects/{pid}/draws/{ref}/adjust", json={"prize_id": ids["rare"]["id"], "count": 1}, headers=h)).status_code == 200
    res = await client.post(f"/api/projects/{pid}/draws/{ref}/adjust", json={"prize_id": ids["common"]["id"], "count": 0}, headers=h)
    assert res.status_code == 200, res.text
    d = (await client.get(f"/api/projects/{pid}/draws/{ref}", headers=h)).json()
    assert [(i["prize_id"], i["count"]) for i in d["items"]] == [(ids["rare"]["id"], 1)]
