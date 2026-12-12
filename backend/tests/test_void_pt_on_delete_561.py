"""#561: 取り消した引きの pt の消費は、ガチャ・イベントを消しても残高に数え直さない。
取り消していない引きの消費は消さずに残す（使った pt は使ったまま）。"""
from sqlalchemy import select

from app.models.listener import ListenerPtEntry
from tests.test_p0_integration import _setup


async def _bal(client, h, lid):
    r = await client.get(f"/api/listeners/{lid}", headers=h)
    assert r.status_code == 200, r.text
    return r.json()["pt_balance"]


async def _voided_and_kept_draws(client, token, pid):
    """500pt 入れる → 3 連（300pt）を引いて取り消す → 2 連（200pt）を引いたまま。残高は 300。"""
    base, h, _ = await _setup(client, token, pid, pt_per_roll=100, bundle=(11, 1000))
    t = (await client.post(f"/api/projects/{pid}/targets", json={"name": "ゆき"}, headers=h)).json()
    lid = t["listener_id"]
    assert (await client.post(f"/api/listeners/{lid}/pt-entries", json={"pt": 500}, headers=h)).status_code in (200, 201)
    r = (await client.post(f"{base}/roll", json={"target_id": t["id"], "count": 3, "use_balance": True}, headers=h)).json()
    assert r["balance_used"] == 300
    assert (await client.post(f"/api/projects/{pid}/draws/d{r['draw_id']}/void", headers=h)).status_code == 200
    r2 = (await client.post(f"{base}/roll", json={"target_id": t["id"], "count": 2, "use_balance": True}, headers=h)).json()
    assert r2["balance_used"] == 200
    assert await _bal(client, h, lid) == 300
    return base, h, lid


async def _entry_pts(db_session, lid):
    db_session.expire_all()
    return sorted((await db_session.scalars(select(ListenerPtEntry.pt).where(ListenerPtEntry.listener_id == lid))).all())


async def test_delete_project_keeps_voided_draw_uncounted(client, db_session, test_user_token, test_project):
    pid = test_project.id
    _, h, lid = await _voided_and_kept_draws(client, test_user_token, pid)
    assert (await client.delete(f"/api/projects/{pid}", headers=h)).status_code == 204
    assert await _bal(client, h, lid) == 300
    assert await _entry_pts(db_session, lid) == [-200, 500]  # 取り消した引きの消費だけ消え、引いたままの消費は残る


async def test_delete_gacha_keeps_voided_draw_uncounted(client, db_session, test_user_token, test_project):
    pid = test_project.id
    base, h, lid = await _voided_and_kept_draws(client, test_user_token, pid)
    assert (await client.delete(base, headers=h)).status_code == 204
    assert await _bal(client, h, lid) == 300
    assert await _entry_pts(db_session, lid) == [-200, 500]
