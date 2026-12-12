"""#574: コンプと配ポス特典を一緒に送る要求は 422 で断る（配ポスを引かずに使った扱いにしない）。"""
from sqlalchemy import select

from app.models.distribution import DistributionBonusUse
from tests.test_p0_integration import _setup
from tests.test_pity_paid_124 import no_rate_limit  # noqa: F401

MSG = "コンプと配ポス特典は一緒に引けません。どちらか一方だけにしてください。"


async def _gacha(client, test_user_token, test_project):
    base, h, ids = await _setup(client, test_user_token, test_project.id)
    r = await client.patch(base, json={"completion_pt": 500, "free_roll_count": 3}, headers=h)
    assert r.status_code == 200, r.text
    return base, h


async def test_comp_with_haipos_is_refused(client, db_session, test_user_token, test_project, test_target):
    tid = test_target.id
    base, h = await _gacha(client, test_user_token, test_project)
    r = await client.post(f"{base}/roll", json={"target_id": tid, "comp": True, "haipos": True}, headers=h)
    assert r.status_code == 422, r.text
    assert any(MSG in e["message"] for e in r.json()["errors"]), r.json()
    db_session.expire_all()
    assert (await db_session.execute(select(DistributionBonusUse.id))).all() == []
    # 配ポス特典は残っているので、あとで配ポスだけで引ける
    r = await client.post(f"{base}/roll", json={"target_id": tid, "haipos": True}, headers=h)
    assert r.status_code == 200, r.text
    assert r.json()["haipos_rolls"] == 3


async def test_comp_alone_still_works(client, test_user_token, test_project, test_target):
    tid = test_target.id
    base, h = await _gacha(client, test_user_token, test_project)
    r = await client.post(f"{base}/test-roll", json={"target_id": tid, "comp": True, "haipos": False}, headers=h)
    assert r.status_code == 200, r.text
    r = await client.post(f"{base}/roll", json={"target_id": tid, "comp": True}, headers=h)
    assert r.status_code == 200, r.text
