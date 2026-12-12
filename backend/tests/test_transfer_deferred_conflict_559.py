"""#559: 在庫切れの持ち越しが付いた引きを、同じ景品の持ち越しを持つメンバーへ引きごと移すと 500 にならず、何も変えずに 409 で断る。"""
import pytest
from sqlalchemy import select

from app.models.file import File
from app.models.gacha import DeferredPityGrant, GachaDraw
from tests.test_pity_paid_124 import H, _activate, _gacha


@pytest.fixture(autouse=True)
def no_rate_limit(monkeypatch):
    from app.middleware import rate_limit as rl

    async def _allow(*a, **k):
        return None
    monkeypatch.setattr(rl, "check_rate_limit", _allow)


async def _grants(db_session, sid):
    db_session.expire_all()
    rows = (await db_session.execute(select(
        DeferredPityGrant.id, DeferredPityGrant.target_id, DeferredPityGrant.gacha_prize_id,
        DeferredPityGrant.status, DeferredPityGrant.draw_id,
    ).where(DeferredPityGrant.gacha_set_id == sid).order_by(DeferredPityGrant.id))).all()
    return [tuple(r) for r in rows]


async def test_refused_when_destination_has_same_deferred_prize(client, db_session, test_user_token, test_project, test_target, test_target2):
    h, pid, t1, t2 = H(test_user_token), test_project.id, test_target.id, test_target2.id
    sid, base, ids = await _gacha(client, h, pid, [("A", 1), ("B", 0)])
    await _activate(client, h, base, pity_enabled=True, pity_count=1)
    f = await db_session.get(File, ids["fB"])
    f.stock_quantity = 0
    await db_session.commit()
    r1 = await client.post(f"{base}/roll", json={"target_id": t1, "count": 1}, headers=h)
    r2 = await client.post(f"{base}/roll", json={"target_id": t2, "count": 1}, headers=h)
    assert r1.status_code == r2.status_code == 200
    d1 = r1.json()["draw_id"]
    before = await _grants(db_session, sid)
    assert sorted((t, p) for _, t, p, _, _ in before) == sorted([(t1, ids["B"]), (t2, ids["B"])])

    rr = await client.post(f"/api/projects/{pid}/draws/d{d1}/transfer", json={"target_id": t2}, headers=h)
    assert rr.status_code == 409, rr.text
    assert "持ち越し" in rr.json()["detail"]
    # 何も変わらない
    assert await _grants(db_session, sid) == before
    assert await db_session.scalar(select(GachaDraw.target_id).where(GachaDraw.id == d1)) == t1


async def test_deferred_moves_when_destination_has_none(client, db_session, test_user_token, test_project, test_target, test_target2):
    """移す先に同じ景品の持ち越しが無ければ、今まで通り持ち越しも一緒に移る。"""
    h, pid, t1, t2 = H(test_user_token), test_project.id, test_target.id, test_target2.id
    sid, base, ids = await _gacha(client, h, pid, [("A", 1), ("B", 0)])
    await _activate(client, h, base, pity_enabled=True, pity_count=1)
    f = await db_session.get(File, ids["fB"])
    f.stock_quantity = 0
    await db_session.commit()
    r1 = await client.post(f"{base}/roll", json={"target_id": t1, "count": 1}, headers=h)
    assert r1.status_code == 200
    d1 = r1.json()["draw_id"]
    rr = await client.post(f"/api/projects/{pid}/draws/d{d1}/transfer", json={"target_id": t2}, headers=h)
    assert rr.status_code == 200, rr.text
    assert [(t, p, d) for _, t, p, _, d in await _grants(db_session, sid)] == [(t2, ids["B"], d1)]
