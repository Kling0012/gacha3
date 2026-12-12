"""頼んだ有料の回数を引けなかった時は、引けた回数で pt と余りを取る（#489、端末の draw.ts #124-3 と同じ）。"""
import pytest
from sqlalchemy import select, text

from app.models.gacha import GachaDraw
from tests.test_pity_paid_124 import H, _activate, _gacha


@pytest.fixture(autouse=True)
def no_rate_limit(monkeypatch):
    from app.middleware import rate_limit as rl

    async def _allow(*a, **k):
        return None
    monkeypatch.setattr(rl, "check_rate_limit", _allow)


async def _pt(client, h, pid, sid, tid):
    return (await client.get(f"/api/projects/{pid}/gacha-sets/{sid}/progress?target_id={tid}", headers=h)).json()["pt_spent"]


async def _draw_pt(db_session, did):
    db_session.expire_all()
    return await db_session.scalar(select(GachaDraw.pt_total).where(GachaDraw.id == did))


async def _stock(db_session, ids, names, qty):
    for n in names:
        await db_session.execute(text("UPDATE files SET stock_quantity = :q WHERE id = :f"), {"q": qty, "f": ids["f" + n]})
    await db_session.commit()
    db_session.expire_all()


async def test_exhaustible_with_pity_charges_only_drawn_rolls(client, db_session, test_user_token, test_project, test_target):
    h = H(test_user_token)
    pid, tid = test_project.id, test_target.id
    sid, base, ids = await _gacha(client, h, pid, [("A", 1), ("B", 1), ("C", 1)], draw_mode="exhaustible_target", pt_per_roll=100)
    await _activate(client, h, base, pity_enabled=True, pity_count=2)
    r = await client.post(f"{base}/roll", json={"target_id": tid, "count": 10}, headers=h)
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["total_rolls"] == 3
    assert body["pt_spent"] == 300
    assert await _draw_pt(db_session, body["draw_id"]) == 300
    assert await _pt(client, h, pid, sid, tid) == 300


async def test_stock_stop_charges_only_drawn_rolls(client, db_session, test_user_token, test_project, test_target):
    h = H(test_user_token)
    pid, tid = test_project.id, test_target.id
    sid, base, ids = await _gacha(client, h, pid, [("A", 1), ("B", 1)], pt_per_roll=100)
    await _stock(db_session, ids, "AB", 1)
    await _activate(client, h, base)
    r = await client.post(f"{base}/roll", json={"target_id": tid, "count": 5}, headers=h)
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["total_rolls"] == 2 and body["pt_spent"] == 200
    assert await _draw_pt(db_session, body["draw_id"]) == 200
    assert await _pt(client, h, pid, sid, tid) == 200


async def test_pt_mode_returns_unused_pt_as_leftover(client, db_session, test_user_token, test_project, test_target):
    h = H(test_user_token)
    pid, tid = test_project.id, test_target.id
    sid, base, ids = await _gacha(client, h, pid, [("A", 1), ("B", 1)], pt_per_roll=100)
    await _stock(db_session, ids, "AB", 1)
    await _activate(client, h, base)
    r = await client.post(f"{base}/roll", json={"target_id": tid, "pt": 550}, headers=h)
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["pt_spent"] == 200 and body["pt_leftover"] == 350
    assert await _pt(client, h, pid, sid, tid) == 200


async def test_enough_stock_keeps_full_price(client, db_session, test_user_token, test_project, test_target):
    h = H(test_user_token)
    pid, tid = test_project.id, test_target.id
    sid, base, ids = await _gacha(client, h, pid, [("A", 1), ("B", 1)], pt_per_roll=100)
    await _activate(client, h, base)
    r = await client.post(f"{base}/roll", json={"target_id": tid, "count": 3}, headers=h)
    assert r.status_code == 200, r.text
    assert r.json()["pt_spent"] == 300
    assert await _pt(client, h, pid, sid, tid) == 300
