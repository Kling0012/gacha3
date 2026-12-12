"""頼んだより少なく引けた時は、応答の paid_rolls・haipos_rolls を引けた数にし、
配ポスの無料分を 1 回も引けなかった時は配ポスを使った扱いにしない（#537、端末の draw.ts と同じ）。
残り 3 の引き切り（メンバーごと、1 連 100pt、天井 2 連）。景品は 3 つとも 1 回ずつ出るので結果は決まる。"""
import pytest
from sqlalchemy import func, select

from app.models.distribution import DistributionBonusUse
from app.models.gacha import GachaDraw
from app.services import roll_store
from tests.test_pity_paid_124 import H, _activate, _gacha


@pytest.fixture(autouse=True)
def no_rate_limit(monkeypatch):
    from app.middleware import rate_limit as rl

    async def _allow(*a, **k):
        return None
    monkeypatch.setattr(rl, "check_rate_limit", _allow)


async def _setup(client, h, pid, free_roll_count=0):
    extra = {"free_roll_count": free_roll_count} if free_roll_count else {}
    sid, base, ids = await _gacha(client, h, pid, [("A", 1), ("B", 1), ("C", 1)], draw_mode="exhaustible_target",
                                  pt_per_roll=100, **extra)
    await _activate(client, h, base, pity_enabled=True, pity_count=2)
    return sid, base


async def _uses(db_session, sid):
    db_session.expire_all()
    return await db_session.scalar(select(func.count(DistributionBonusUse.id)).where(DistributionBonusUse.gacha_set_id == sid))


async def _stored(db_session, draw_id):
    """記録した引きの有料・無料の数（天井のおまけは除く）。"""
    db_session.expire_all()
    rolls = roll_store.expand(await db_session.get(GachaDraw, draw_id))
    paid = sum(1 for r in rolls if not r.is_pity and not r.is_free_draw)
    free = sum(1 for r in rolls if not r.is_pity and r.is_free_draw)
    return paid, free


async def test_short_draw_reports_drawn_paid_rolls(client, db_session, test_user_token, test_project, test_target):
    h, pid, tid = H(test_user_token), test_project.id, test_target.id
    sid, base = await _setup(client, h, pid)
    r = await client.post(f"{base}/roll", json={"target_id": tid, "count": 10}, headers=h)
    assert r.status_code == 200, r.text
    d = r.json()
    assert d["paid_rolls"] == 3 and d["haipos_rolls"] == 0
    assert d["pt_spent"] == 300
    assert await _stored(db_session, d["draw_id"]) == (3, 0)


async def test_haipos_not_used_when_no_free_roll_drawn(client, db_session, test_user_token, test_project, test_target):
    h, pid, tid = H(test_user_token), test_project.id, test_target.id
    sid, base = await _setup(client, h, pid, free_roll_count=2)
    r = await client.post(f"{base}/roll", json={"target_id": tid, "count": 3, "haipos": True}, headers=h)
    assert r.status_code == 200, r.text
    d = r.json()
    assert d["paid_rolls"] == 3 and d["haipos_rolls"] == 0
    assert await _stored(db_session, d["draw_id"]) == (3, 0)
    assert await _uses(db_session, sid) == 0
    # あとで配ポスを使える
    r2 = await client.post(f"{base}/distribution-bonus", json={"target_id": tid}, headers=h)
    assert r2.status_code == 200, r2.text


async def test_haipos_partly_drawn_is_used(client, db_session, test_user_token, test_project, test_target):
    h, pid, tid = H(test_user_token), test_project.id, test_target.id
    sid, base = await _setup(client, h, pid, free_roll_count=2)
    r = await client.post(f"{base}/roll", json={"target_id": tid, "count": 2, "haipos": True}, headers=h)
    assert r.status_code == 200, r.text
    d = r.json()
    assert d["paid_rolls"] == 2 and d["haipos_rolls"] == 1
    assert d["pt_spent"] == 200
    assert await _stored(db_session, d["draw_id"]) == (2, 1)
    assert await _uses(db_session, sid) == 1


async def test_full_draw_counts_unchanged(client, db_session, test_user_token, test_project, test_target):
    h, pid, tid = H(test_user_token), test_project.id, test_target.id
    sid, base = await _setup(client, h, pid, free_roll_count=2)
    r = await client.post(f"{base}/roll", json={"target_id": tid, "count": 1, "haipos": True}, headers=h)
    assert r.status_code == 200, r.text
    d = r.json()
    assert d["paid_rolls"] == 1 and d["haipos_rolls"] == 2
    assert await _stored(db_session, d["draw_id"]) == (1, 2)
    assert await _uses(db_session, sid) == 1


async def test_test_roll_reports_drawn_counts(client, test_user_token, test_project, test_target):
    h, pid, tid = H(test_user_token), test_project.id, test_target.id
    sid, base = await _setup(client, h, pid, free_roll_count=2)
    r = await client.post(f"{base}/test-roll", json={"target_id": tid, "count": 3, "haipos": True}, headers=h)
    assert r.status_code == 200, r.text
    d = r.json()
    assert d["paid_rolls"] == 3 and d["haipos_rolls"] == 0
