"""#606: pt の記録の一覧（GET /api/pt-entries）の合計は、残高と同じく取り消した引きの自動の消費を数えない。
一覧の行は今まで通り「取り消し」の印つきで出す。"""
import pytest

from tests.test_p0_integration import _setup


@pytest.fixture(autouse=True)
def no_rate_limit(monkeypatch):
    from app.middleware import rate_limit as rl

    async def _allow(*a, **k):
        return None
    monkeypatch.setattr(rl, "check_rate_limit", _allow)


async def test_pt_entries_totals_skip_voided_draw(client, test_user_token, test_project):
    pid = test_project.id
    base, h, _ = await _setup(client, test_user_token, pid, pt_per_roll=100, bundle=(11, 1000))
    t = (await client.post(f"/api/projects/{pid}/targets", json={"name": "ゆき"}, headers=h)).json()
    lid = t["listener_id"]
    assert (await client.post(f"/api/listeners/{lid}/pt-entries", json={"pt": 500}, headers=h)).status_code in (200, 201)
    r = (await client.post(f"{base}/roll", json={"target_id": t["id"], "count": 3, "use_balance": True}, headers=h)).json()
    assert r["balance_used"] == 300

    # 取り消していない間は消費を数える
    d = (await client.get(f"/api/pt-entries?listener_id={lid}", headers=h)).json()
    assert (d["total"], d["total_added"], d["total_used"]) == (200, 500, 300), d

    # 引いた回を取り消す → 残高は 500 に戻り、一覧の合計も同じになる
    assert (await client.post(f"/api/projects/{pid}/draws/d{r['draw_id']}/void", headers=h)).status_code == 200
    bal = (await client.get(f"/api/listeners/{lid}", headers=h)).json()["pt_balance"]
    assert bal == 500
    d = (await client.get(f"/api/pt-entries?listener_id={lid}", headers=h)).json()
    assert (d["total"], d["total_added"], d["total_used"]) == (500, 500, 0), d
    # 行は消えず、取り消しの印つきで残る（メンバーごとの一覧と同じ）
    mine = (await client.get(f"/api/listeners/{lid}/pt-entries", headers=h)).json()
    assert len(d["items"]) == 2, d
    assert sorted(x["voided"] for x in d["items"]) == [False, True], d["items"]
    assert sorted(x["voided"] for x in (mine["items"] if isinstance(mine, dict) else mine)) == [False, True]
