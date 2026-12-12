"""#572: 「好きな物と交換」の天井は、当たりの在庫がすべて 0 でも権利を作る（選ぶ時に在庫を確かめる）。"""
from app.models.file import File
from tests.test_pity_paid_124 import H, _activate, _gacha, no_rate_limit  # noqa: F401

CHOICE_EVERY_3 = [{"type": "every_n", "index": 0, "every_n": 3, "quantity": 1, "reward": "choice"}]


async def _setup(client, db_session, h, pid, lose=True):
    sid, base, ids = await _gacha(client, h, pid, [("当たり", 1)])
    if lose:
        r = await client.post(f"{base}/prizes", json={"name": "ハズレ", "weight": 100, "is_lose": True}, headers=h)
        assert r.status_code in (200, 201), r.text
    await _activate(client, h, base, pity_enabled=True, pity_rules=CHOICE_EVERY_3)
    fid = ids["f当たり"]
    f = await db_session.get(File, fid)
    f.stock_quantity = 0  # 当たりは売り切れ
    await db_session.commit()
    return base, ids, fid


async def _pending(client, h, base):
    return (await client.get(f"{base}/pity-grants?status=pending", headers=h)).json()["items"]


async def test_choice_grant_kept_when_all_winning_stock_zero(client, db_session, test_user_token, test_project, test_target):
    h, pid, tid = H(test_user_token), test_project.id, test_target.id
    base, ids, fid = await _setup(client, db_session, h, pid)
    d = (await client.post(f"{base}/roll", json={"target_id": tid, "count": 3}, headers=h)).json()
    assert d["total_rolls"] == 3
    assert d["pity_choice_new"] == 1
    assert d["pity_pending"] == 1
    items = await _pending(client, h, base)
    assert len(items) == 1, items
    gid = items[0]["id"]
    # 選ぶ時は今まで通り在庫を確かめる（売り切れは断り、権利は残る）
    res = await client.post(f"{base}/pity-grants/{gid}/choose", json={"prize_id": ids["当たり"]}, headers=h)
    assert res.status_code == 422, res.text
    assert res.json()["detail"] == "景品の在庫がありません"
    assert [x["id"] for x in await _pending(client, h, base)] == [gid]
    # 在庫を足せば選べる
    f = await db_session.get(File, fid)
    f.stock_quantity = 1
    await db_session.commit()
    res = await client.post(f"{base}/pity-grants/{gid}/choose", json={"prize_id": ids["当たり"]}, headers=h)
    assert res.status_code == 200, res.text
    assert await _pending(client, h, base) == []


async def test_test_roll_matches_real_roll_when_stockout(client, db_session, test_user_token, test_project, test_target):
    h, pid, tid = H(test_user_token), test_project.id, test_target.id
    base, ids, fid = await _setup(client, db_session, h, pid)
    t = (await client.post(f"{base}/test-roll", json={"target_id": tid, "count": 3}, headers=h)).json()
    r = (await client.post(f"{base}/roll", json={"target_id": tid, "count": 3}, headers=h)).json()
    assert (t["pity_choice_new"], t["pity_pending"]) == (1, 1)
    assert (r["pity_choice_new"], r["pity_pending"]) == (1, 1)


async def test_no_winning_prize_reports_no_choice(client, test_user_token, test_project, test_target):
    """当たりが 1 つも無いガチャでは選べる物が無いので、権利は出来ず、応答も 0 件と出す。"""
    h, pid, tid = H(test_user_token), test_project.id, test_target.id
    sid, base, ids = await _gacha(client, h, pid, [])
    r = await client.post(f"{base}/prizes", json={"name": "ハズレ", "weight": 100, "is_lose": True}, headers=h)
    assert r.status_code in (200, 201), r.text
    await _activate(client, h, base, pity_enabled=True, pity_rules=CHOICE_EVERY_3)
    t = (await client.post(f"{base}/test-roll", json={"target_id": tid, "count": 3}, headers=h)).json()
    d = (await client.post(f"{base}/roll", json={"target_id": tid, "count": 3}, headers=h)).json()
    assert (t["pity_choice_new"], t["pity_pending"]) == (0, 0)
    assert (d["total_rolls"], d["pity_choice_new"], d["pity_pending"]) == (3, 0, 0)
    assert await _pending(client, h, base) == []
