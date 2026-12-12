"""#577: 試しに引くでも、頼んだより少なく引けた時は本番と同じく引けた分の pt を出す（#489 と同じ）。"""
import pytest

from app.models.file import File
from tests.test_pity_paid_124 import H, _activate, _gacha, no_rate_limit  # noqa: F401


@pytest.mark.parametrize("ask", [{"count": 10}, {"pt": 1000}])
async def test_test_roll_pt_matches_real_roll_when_fewer_drawn(ask, client, db_session, test_user_token, test_project, test_target):
    h, pid, tid = H(test_user_token), test_project.id, test_target.id
    sid, base, ids = await _gacha(client, h, pid, [("A", 1)], pt_per_roll=100)
    await _activate(client, h, base)
    f = await db_session.get(File, ids["fA"])
    f.stock_quantity = 3  # 3 連までしか引けない
    await db_session.commit()
    t = (await client.post(f"{base}/test-roll", json={"target_id": tid, **ask}, headers=h)).json()
    r = (await client.post(f"{base}/roll", json={"target_id": tid, **ask}, headers=h)).json()
    assert (r["total_rolls"], r["pt_spent"]) == (3, 300), r
    assert (t["total_rolls"], t["pt_spent"], t["pt_leftover"]) == (3, 300, r["pt_leftover"]), t
