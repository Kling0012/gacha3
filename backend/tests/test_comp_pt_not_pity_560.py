"""#560: コンプで使った pt は累計 pt の天井（total_pt）に数えない（端末の tally.ts・draw.ts と同じ）。
/progress の pt_spent にも入れない。コンプの pt は使った pt としては記録に残す。
B は重み 0 で、ふだんの抽選には出ない（天井で名指しした時だけ）。"""
import pytest

from app.services import roll_store
from tests.test_pity_paid_124 import H, _activate, _gacha


@pytest.fixture(autouse=True)
def no_rate_limit(monkeypatch):
    from app.middleware import rate_limit as rl

    async def _allow(*a, **k):
        return None
    monkeypatch.setattr(rl, "check_rate_limit", _allow)


async def _setup(client, h, pid):
    sid, base, ids = await _gacha(client, h, pid, [("X", 1), ("B", 0)], pt_per_roll=100, completion_pt=1000)
    await _activate(client, h, base, pity_enabled=True, pity_rules=[
        {"type": "total_pt", "index": 0, "n": 1100, "quantity": 1, "prize_ids": [ids["B"]]}])
    return sid, base, ids


async def _roll(client, base, h, body):
    r = await client.post(f"{base}/roll?detail=rolls", json=body, headers=h)
    assert r.status_code == 200, r.text
    return r.json()


async def test_comp_pt_is_not_counted_for_total_pt_pity(client, db_session, test_user_token, test_project, test_target):
    h, pid, tid = H(test_user_token), test_project.id, test_target.id
    sid, base, ids = await _setup(client, h, pid)

    d = await _roll(client, base, h, {"target_id": tid, "comp": True})
    assert d["pt_spent"] == 1000

    # コンプの後の 1 連（100 pt）。累計 pt は 100 なので天井の B は付かない
    d = await _roll(client, base, h, {"target_id": tid, "count": 1})
    assert [x for x in d["results"] if x["is_pity"]] == [], d["results"]

    prog = (await client.get(f"{base}/progress", params={"target_id": tid}, headers=h)).json()
    assert prog["pt_spent"] == 100

    # 有料で 1000 pt 分引いて累計 1100 pt に届いた回で付く
    d = await _roll(client, base, h, {"target_id": tid, "count": 10})
    pity = [x for x in d["results"] if x["is_pity"]]
    assert [x["prize_id"] for x in pity] == [ids["B"]], d["results"]

    prog = (await client.get(f"{base}/progress", params={"target_id": tid}, headers=h)).json()
    assert prog["pt_spent"] == 1100

    # コンプの pt は使った pt として記録に残っている
    recorded = await roll_store.sum_pt(db_session, lambda L: L.c.gacha_set_id == sid, lambda L: L.c.target_id == tid)
    assert recorded == 2100
