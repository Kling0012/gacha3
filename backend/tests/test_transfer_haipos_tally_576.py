"""取り込みの開始値で配ポスを使ったメンバーへ、配ポスを使った引きを引きごと移すのは断る（#576）。"""
import pytest

from app.models.distribution import DistributionBonusUse
from app.models.gacha import GachaDraw, GachaTargetTally
from sqlalchemy import select
from tests.test_haipos_once_120 import _set as _haipos_set


@pytest.fixture(autouse=True)
def no_rate_limit(monkeypatch):
    from app.middleware import rate_limit as rl

    async def _allow(*a, **k):
        return None
    monkeypatch.setattr(rl, "check_rate_limit", _allow)


async def test_transfer_haipos_draw_to_member_who_used_haipos_in_import(client, db_session, test_user_token):
    h = {"Authorization": f"Bearer {test_user_token}"}
    pid, sid, tid = await _haipos_set(client, h)
    tid2 = (await client.post(f"/api/projects/{pid}/targets", json={"name": "うみ"}, headers=h)).json()["id"]
    # うみ は端末からの取り込みで、このガチャの配ポスをもう使っている
    db_session.add(GachaTargetTally(gacha_set_id=sid, target_id=tid2, paid_rolls=1, pt_spent=0, haipos_used=True, prizes={},
                                    source="local_import"))
    await db_session.commit()
    url = f"/api/projects/{pid}/gacha-sets/{sid}"
    assert (await client.post(f"{url}/roll", json={"target_id": tid2, "count": 1, "haipos": True}, headers=h)).status_code == 409
    r1 = await client.post(f"{url}/roll", json={"target_id": tid, "count": 1, "haipos": True}, headers=h)
    assert r1.status_code == 200, r1.text
    did = r1.json()["draw_id"]
    r = await client.post(f"/api/projects/{pid}/draws/d{did}/transfer", json={"target_id": tid2}, headers=h)
    assert r.status_code == 409, r.text
    assert "配ポス" in r.json()["detail"]
    # 何も変えない: 引きも配ポスの使用も そら のまま
    db_session.expire_all()
    assert (await db_session.get(GachaDraw, did)).target_id == tid
    assert (await db_session.scalar(select(DistributionBonusUse.target_id).where(DistributionBonusUse.draw_id == did))) == tid
    # 配ポスを使っていない引きは、これまでどおり移せる
    r2 = await client.post(f"{url}/roll", json={"target_id": tid, "count": 1}, headers=h)
    assert r2.status_code == 200, r2.text
    r3 = await client.post(f"/api/projects/{pid}/draws/d{r2.json()['draw_id']}/transfer", json={"target_id": tid2}, headers=h)
    assert r3.status_code == 200, r3.text
