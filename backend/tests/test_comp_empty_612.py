"""#612: 渡せる景品が 1 つも無いコンプは断らずに通すが、記録も pt も残さない。応答の pt_spent も 0 にする。"""
from sqlalchemy import func, select

from app.models.gacha import GachaDraw
from tests.test_pity_paid_124 import H, _activate, _gacha, no_rate_limit  # noqa: F401


async def test_comp_with_nothing_to_give_spends_no_pt(client, db_session, test_user_token, test_project, test_target):
    pid, tid = test_project.id, test_target.id
    h = H(test_user_token)
    sid, base, ids = await _gacha(client, h, pid, [("A", 1)], draw_mode="exhaustible_target")
    await _activate(client, h, base, completion_pt=5000)
    r = await client.post(f"{base}/roll", json={"target_id": tid, "count": 1}, headers=h)
    assert r.status_code == 200, r.text

    # もう全部持っている: コンプで渡す物は 0 個。断らないが pt は 0
    r = await client.post(f"{base}/roll", json={"target_id": tid, "comp": True}, headers=h)
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["total_rolls"] == 0
    assert body["draw_id"] is None
    assert body["pt_spent"] == 0, "渡す景品が無いのに、応答にコンプの pt が出ている"
    db_session.expire_all()
    n = (await db_session.execute(select(func.count(GachaDraw.id)).where(GachaDraw.gacha_set_id == sid))).scalar_one()
    assert n == 1  # 最初の 1 連だけ

    # 試しで引いても同じ
    r = await client.post(f"{base}/test-roll", json={"target_id": tid, "comp": True}, headers=h)
    assert r.status_code == 200, r.text
    assert r.json()["pt_spent"] == 0


async def test_comp_with_prizes_still_spends_comp_pt(client, test_user_token, test_project, test_target):
    pid, tid = test_project.id, test_target.id
    h = H(test_user_token)
    sid, base, ids = await _gacha(client, h, pid, [("A", 1), ("B", 1)], draw_mode="exhaustible_target")
    await _activate(client, h, base, completion_pt=5000)
    r = await client.post(f"{base}/roll", json={"target_id": tid, "comp": True}, headers=h)
    assert r.status_code == 200, r.text
    assert r.json()["total_rolls"] == 2
    assert r.json()["pt_spent"] == 5000
