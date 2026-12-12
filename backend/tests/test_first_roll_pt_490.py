"""1 回目の行を個数直し・一部の移しで外しても、回の pt は消えない（#490）。"""
import pytest
from sqlalchemy import select, text

from app.models.gacha import GachaDraw


@pytest.fixture(autouse=True)
def no_rate_limit(monkeypatch):
    from app.middleware import rate_limit as rl

    async def _allow(*a, **k):
        return None
    monkeypatch.setattr(rl, "check_rate_limit", _allow)


async def _setup(client, h, pid, tid, db_session):
    """景品 B を在庫 0 にして A だけが出る 100 pt の 1 回引きをし、後から B を 1 個足す → 回は [A(100 pt), B(0 pt)]。"""
    s = (await client.post(f"/api/projects/{pid}/gacha-sets", json={"name": "pt", "draw_mode": "repeatable", "probability_mode": "weight", "pt_per_roll": 100}, headers=h)).json()
    base = f"/api/projects/{pid}/gacha-sets/{s['id']}"
    ids = {}
    for name in ("A", "B"):
        f = (await client.post(f"/api/projects/{pid}/files/text", json={"label": name, "content": name}, headers=h)).json()
        ids[name] = (await client.post(f"{base}/prizes", json={"name": name, "weight": 1, "file_id": f["id"]}, headers=h)).json()["id"]
        ids["f" + name] = f["id"]
    await db_session.execute(text("UPDATE files SET stock_quantity = 0 WHERE id = :f"), {"f": ids["fB"]})
    await db_session.commit()
    assert (await client.post(f"{base}/activate", headers=h)).status_code == 200
    r = (await client.post(f"{base}/roll", json={"target_id": tid, "count": 1}, headers=h)).json()
    await db_session.execute(text("UPDATE files SET stock_quantity = 5 WHERE id = :f"), {"f": ids["fB"]})
    await db_session.commit()
    db_session.expire_all()
    ref = f"d{r['draw_id']}"
    r2 = await client.post(f"/api/projects/{pid}/draws/{ref}/adjust", json={"prize_id": ids["B"], "count": 1}, headers=h)
    assert r2.status_code == 200, r2.text
    return s["id"], ref, r["draw_id"], ids


async def _pt(client, h, pid, sid, tid):
    return (await client.get(f"/api/projects/{pid}/gacha-sets/{sid}/progress?target_id={tid}", headers=h)).json()["pt_spent"]


async def _dash(client, h, pid):
    return (await client.get(f"/api/projects/{pid}/dashboard", headers=h)).json()["pt_total"]


async def _draw_pt(db_session, did):
    db_session.expire_all()
    return await db_session.scalar(select(GachaDraw.pt_total).where(GachaDraw.id == did))


async def test_adjust_first_roll_to_zero_keeps_pt(client, db_session, test_user_token, test_project, test_target):
    h = {"Authorization": f"Bearer {test_user_token}"}
    pid, tid = test_project.id, test_target.id
    sid, ref, did, ids = await _setup(client, h, pid, tid, db_session)
    assert await _pt(client, h, pid, sid, tid) == 100 and await _dash(client, h, pid) == 100
    r = await client.post(f"/api/projects/{pid}/draws/{ref}/adjust", json={"prize_id": ids["A"], "count": 0}, headers=h)
    assert r.status_code == 200, r.text
    assert await _draw_pt(db_session, did) == 100
    assert await _pt(client, h, pid, sid, tid) == 100 and await _dash(client, h, pid) == 100


async def test_transfer_first_roll_keeps_pt_with_source(client, db_session, test_user_token, test_project, test_target, test_target2):
    h = {"Authorization": f"Bearer {test_user_token}"}
    pid, tid, t2 = test_project.id, test_target.id, test_target2.id
    sid, ref, did, ids = await _setup(client, h, pid, tid, db_session)
    r = await client.post(f"/api/projects/{pid}/draws/{ref}/transfer", json={"target_id": t2, "prize_id": ids["A"], "count": 1}, headers=h)
    assert r.status_code == 200, r.text
    assert await _draw_pt(db_session, did) == 100
    assert await _pt(client, h, pid, sid, tid) == 100 and await _pt(client, h, pid, sid, t2) == 0
    assert await _dash(client, h, pid) == 100


async def test_removing_every_row_of_paid_draw_is_refused(client, db_session, test_user_token, test_project, test_target, test_target2):
    h = {"Authorization": f"Bearer {test_user_token}"}
    pid, tid, t2 = test_project.id, test_target.id, test_target2.id
    sid, ref, did, ids = await _setup(client, h, pid, tid, db_session)
    assert (await client.post(f"/api/projects/{pid}/draws/{ref}/adjust", json={"prize_id": ids["B"], "count": 0}, headers=h)).status_code == 200
    r = await client.post(f"/api/projects/{pid}/draws/{ref}/adjust", json={"prize_id": ids["A"], "count": 0}, headers=h)
    assert r.status_code == 400 and "取り消す" in r.json()["detail"]
    r = await client.post(f"/api/projects/{pid}/draws/{ref}/transfer", json={"target_id": t2, "prize_id": ids["A"], "count": 1}, headers=h)
    assert r.status_code == 400
    assert await _draw_pt(db_session, did) == 100
    assert await _pt(client, h, pid, sid, tid) == 100 and await _pt(client, h, pid, sid, t2) == 0


async def test_dropping_unpaid_rows_unchanged(client, db_session, test_user_token, test_project, test_target):
    h = {"Authorization": f"Bearer {test_user_token}"}
    pid, tid = test_project.id, test_target.id
    sid, ref, did, ids = await _setup(client, h, pid, tid, db_session)
    r = await client.post(f"/api/projects/{pid}/draws/{ref}/adjust", json={"prize_id": ids["B"], "count": 0}, headers=h)
    assert r.status_code == 200
    assert await _draw_pt(db_session, did) == 100 and await _pt(client, h, pid, sid, tid) == 100
