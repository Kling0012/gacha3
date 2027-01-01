"""#699: 権利を作った引きを先に取り消し、次に交換（#573）や持ち越し（#604）で渡した景品の引きを取り消すと、
権利は交換待ち・「まだ渡していない」に戻らず「取り消し」になる（逆の順で取り消した時と同じ）。
権利を作った引きを戻すと交換待ち・「まだ渡していない」に戻る。"""
import pytest
from sqlalchemy import select

from app.models.gacha import DeferredPityGrant, GachaDraw, GachaPityGrant
from tests.test_p0_integration import _setup
from tests.test_void_deferred_delivery_604 import _deferred, _delivered, _process


@pytest.fixture(autouse=True)
def no_rate_limit(monkeypatch):
    from app.middleware import rate_limit as rl

    async def _allow(*a, **k):
        return None
    monkeypatch.setattr(rl, "check_rate_limit", _allow)


async def _act(client, pid, h, draw_id, action):
    r = await client.post(f"/api/projects/{pid}/draws/d{draw_id}/{action}", headers=h)
    assert r.status_code == 200, r.text


async def _choice_status(db_session):
    db_session.expire_all()
    return [g.status for g in (await db_session.execute(select(GachaPityGrant).order_by(GachaPityGrant.id))).scalars().all()]


async def _choice_delivered(client, db_session, token, pid, tid):
    base, h, ids = await _setup(client, token, pid, rules=lambda **k: [
        {"type": "every_n", "index": 0, "every_n": 10, "quantity": 1, "reward": "choice"}])
    src = (await client.post(f"{base}/roll", json={"target_id": tid, "count": 10}, headers=h)).json()
    assert src["pity_pending"] == 1
    g = (await client.get(f"{base}/pity-grants?status=pending", headers=h)).json()["items"][0]
    r = await client.post(f"{base}/pity-grants/{g['id']}/choose", json={"prize_id": ids["rare"]["id"]}, headers=h)
    assert r.status_code == 200, r.text
    db_session.expire_all()
    delivery = await db_session.scalar(select(GachaDraw.id).where(GachaDraw.kind == "pity", GachaDraw.target_id == tid))
    return base, h, src["draw_id"], delivery


async def test_void_creator_then_choice_delivery_voids_grant(client, db_session, test_user_token, test_project, test_target):
    pid, tid = test_project.id, test_target.id
    base, h, src, delivery = await _choice_delivered(client, db_session, test_user_token, pid, tid)
    await _act(client, pid, h, src, "void")
    await _act(client, pid, h, delivery, "void")
    assert await _choice_status(db_session) == ["voided"]
    assert (await client.get(f"{base}/pity-grants?status=pending", headers=h)).json()["items"] == []
    # 権利を作った引きを戻すと交換待ちに戻り、渡した景品の引きを戻すと「渡した」に戻る
    await _act(client, pid, h, src, "restore")
    assert await _choice_status(db_session) == ["pending"]
    await _act(client, pid, h, delivery, "restore")
    assert await _choice_status(db_session) == ["granted"]


async def test_void_creator_then_choice_delivery_restore_delivery_first(client, db_session, test_user_token, test_project, test_target):
    pid, tid = test_project.id, test_target.id
    base, h, src, delivery = await _choice_delivered(client, db_session, test_user_token, pid, tid)
    await _act(client, pid, h, src, "void")
    await _act(client, pid, h, delivery, "void")
    await _act(client, pid, h, delivery, "restore")
    assert await _choice_status(db_session) == ["granted"]
    await _act(client, pid, h, src, "restore")
    assert await _choice_status(db_session) == ["granted"]


async def test_void_creator_then_deferred_delivery_voids_grant(client, db_session, test_user_token, test_project, test_target):
    pid, tid = test_project.id, test_target.id
    base, h, rare_file, delivery = await _delivered(client, db_session, test_user_token, pid, tid)
    src = await db_session.scalar(select(DeferredPityGrant.draw_id))
    assert src is not None and src != delivery
    await _act(client, pid, h, src, "void")
    await _act(client, pid, h, delivery, "void")
    assert await _deferred(db_session) == ["voided"]
    assert await _process(client, base, h) == 0  # 取り消した引きの持ち越しは、もう渡さない
    await _act(client, pid, h, src, "restore")
    assert await _deferred(db_session) == ["pending"]
