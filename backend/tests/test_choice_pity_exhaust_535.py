"""#535: 引き切りで、天井の「好きな物と交換」と持ち越しの「残り全部確定」が、もう出た景品をもう一度渡さない。"""
from sqlalchemy import select

from app.models.file import File
from app.models.gacha import DeferredPityGrant
from app.services import roll_store
from tests.test_pity_paid_124 import H, _activate, _gacha, no_rate_limit  # noqa: F401

CHOICE_EVERY_2 = [{"type": "every_n", "index": 0, "every_n": 2, "quantity": 1, "reward": "choice"}]


async def _setup_choice(client, h, pid, mode):
    sid, base, ids = await _gacha(client, h, pid, [("A", 1), ("B", 1), ("C", 1), ("D", 1)], draw_mode=mode)
    await _activate(client, h, base, pity_enabled=True, pity_rules=CHOICE_EVERY_2)
    return base, ids


async def _pending_grant(client, h, base):
    items = (await client.get(f"{base}/pity-grants?status=pending", headers=h)).json()["items"]
    assert len(items) == 1, items
    return items[0]["id"]


async def _choose(client, h, base, gid, prize_id):
    return await client.post(f"{base}/pity-grants/{gid}/choose", json={"prize_id": prize_id}, headers=h)


async def test_choice_refuses_prize_drawn_by_other_member_exhaustible_set(client, test_user_token, test_project, test_target, test_target2):
    h, pid, t1, t2 = H(test_user_token), test_project.id, test_target.id, test_target2.id
    base, ids = await _setup_choice(client, h, pid, "exhaustible_set")
    taken = (await client.post(f"{base}/roll?detail=rolls", json={"target_id": t2, "count": 1}, headers=h)).json()["results"][0]["prize_id"]
    r1 = (await client.post(f"{base}/roll?detail=rolls", json={"target_id": t1, "count": 2}, headers=h)).json()
    assert r1["pity_pending"] == 1
    gid = await _pending_grant(client, h, base)
    res = await _choose(client, h, base, gid, taken)
    assert res.status_code == 409, res.text
    assert "もう出ています" in res.json()["detail"]
    # 権利は pending のまま。まだ出ていない景品なら選べる
    assert await _pending_grant(client, h, base) == gid
    drawn = {taken} | {x["prize_id"] for x in r1["results"]}
    left = next(x for x in (ids["A"], ids["B"], ids["C"], ids["D"]) if x not in drawn)
    assert (await _choose(client, h, base, gid, left)).status_code == 200


async def test_choice_refuses_own_prize_exhaustible_target(client, test_user_token, test_project, test_target, test_target2):
    h, pid, t1, t2 = H(test_user_token), test_project.id, test_target.id, test_target2.id
    base, ids = await _setup_choice(client, h, pid, "exhaustible_target")
    r2 = (await client.post(f"{base}/roll?detail=rolls", json={"target_id": t2, "count": 1}, headers=h)).json()
    other = r2["results"][0]["prize_id"]
    r1 = (await client.post(f"{base}/roll?detail=rolls", json={"target_id": t1, "count": 2}, headers=h)).json()
    mine = [x["prize_id"] for x in r1["results"]]
    gid = await _pending_grant(client, h, base)
    res = await _choose(client, h, base, gid, mine[0])
    assert res.status_code == 409, res.text
    assert await _pending_grant(client, h, base) == gid
    if other not in mine:
        # メンバーごとの引き切りなので、ほかのメンバーが引いた景品は選べる
        assert (await _choose(client, h, base, gid, other)).status_code == 200
    else:
        left = next(x for x in (ids["A"], ids["B"], ids["C"], ids["D"]) if x not in mine)
        assert (await _choose(client, h, base, gid, left)).status_code == 200


async def test_choice_allows_owned_prize_repeatable(client, test_user_token, test_project, test_target):
    h, pid, t1 = H(test_user_token), test_project.id, test_target.id
    base, ids = await _setup_choice(client, h, pid, "repeatable")
    r1 = (await client.post(f"{base}/roll?detail=rolls", json={"target_id": t1, "count": 2}, headers=h)).json()
    gid = await _pending_grant(client, h, base)
    assert (await _choose(client, h, base, gid, r1["results"][0]["prize_id"])).status_code == 200


async def test_deferred_pity_skips_prize_drawn_by_other_exhaustible_set(client, db_session, test_user_token, test_project, test_target, test_target2):
    h, pid, t1, t2 = H(test_user_token), test_project.id, test_target.id, test_target2.id
    sid, base, ids = await _gacha(client, h, pid, [("A", 1), ("B", 1), ("C", 1)], draw_mode="exhaustible_set")
    await _activate(client, h, base, pity_enabled=True, pity_count=1)
    fb_id, b_id = ids["fB"], ids["B"]
    fb = await db_session.get(File, fb_id)
    fb.stock_quantity = 0
    await db_session.commit()
    r1 = (await client.post(f"{base}/roll?detail=rolls", json={"target_id": t1, "count": 1}, headers=h)).json()
    assert sorted(x["prize_id"] for x in r1["results"]) == sorted([ids["A"], ids["C"]]), r1
    # B は在庫切れで持ち越し。在庫を足すと、ほかのメンバーが B を引く
    fb = await db_session.get(File, fb_id)
    fb.stock_quantity = 5
    await db_session.commit()
    r2 = (await client.post(f"{base}/roll?detail=rolls", json={"target_id": t2, "count": 1}, headers=h)).json()
    assert [x["prize_id"] for x in r2["results"]] == [b_id], r2
    p = (await client.post(f"{base}/pity-grants/process", headers=h)).json()
    L = roll_store.lines()
    holders = (await db_session.execute(select(L.c.target_id).where(
        L.c.gacha_set_id == sid, L.c.gacha_prize_id == b_id))).scalars().all()
    assert holders == [t2], (p, holders)
    # 渡せない間は在庫切れと同じく持ち越しのまま（pending）。在庫も減らない
    assert p["pending_count"] == 1, p
    db_session.expire_all()
    g = (await db_session.execute(select(DeferredPityGrant).where(DeferredPityGrant.target_id == t1))).scalar_one()
    assert g.status == "pending"
    assert (await db_session.get(File, fb_id)).stock_quantity == 4


async def test_deferred_pity_still_granted_when_not_drawn_exhaustible_set(client, db_session, test_user_token, test_project, test_target):
    h, pid, t1 = H(test_user_token), test_project.id, test_target.id
    sid, base, ids = await _gacha(client, h, pid, [("A", 1), ("B", 1), ("C", 1)], draw_mode="exhaustible_set")
    await _activate(client, h, base, pity_enabled=True, pity_count=1)
    fb_id, b_id = ids["fB"], ids["B"]
    fb = await db_session.get(File, fb_id)
    fb.stock_quantity = 0
    await db_session.commit()
    await client.post(f"{base}/roll?detail=rolls", json={"target_id": t1, "count": 1}, headers=h)
    fb = await db_session.get(File, fb_id)
    fb.stock_quantity = 1
    await db_session.commit()
    p = (await client.post(f"{base}/pity-grants/process", headers=h)).json()
    assert p["pending_count"] == 0, p
    L = roll_store.lines()
    holders = (await db_session.execute(select(L.c.target_id).where(
        L.c.gacha_set_id == sid, L.c.gacha_prize_id == b_id))).scalars().all()
    assert holders == [t1]


async def test_deferred_pity_other_member_holding_ok_exhaustible_target(client, db_session, test_user_token, test_project, test_target, test_target2):
    """メンバーごとの引き切りでは、ほかのメンバーが同じ景品を持っていても持ち越しは渡す（今までどおり）。"""
    h, pid, t1, t2 = H(test_user_token), test_project.id, test_target.id, test_target2.id
    sid, base, ids = await _gacha(client, h, pid, [("A", 1), ("B", 1), ("C", 1)], draw_mode="exhaustible_target")
    await _activate(client, h, base, pity_enabled=True, pity_count=1)
    fb_id, b_id = ids["fB"], ids["B"]
    fb = await db_session.get(File, fb_id)
    fb.stock_quantity = 0
    await db_session.commit()
    await client.post(f"{base}/roll?detail=rolls", json={"target_id": t1, "count": 1}, headers=h)
    fb = await db_session.get(File, fb_id)
    fb.stock_quantity = 5
    await db_session.commit()
    assert (await client.post(f"{base}/roll", json={"target_id": t2, "count": 3}, headers=h)).status_code == 200
    p = (await client.post(f"{base}/pity-grants/process", headers=h)).json()
    assert p["pending_count"] == 0, p
    L = roll_store.lines()
    holders = (await db_session.execute(select(L.c.target_id).where(
        L.c.gacha_set_id == sid, L.c.gacha_prize_id == b_id))).scalars().all()
    assert sorted(holders) == sorted([t1, t2])
