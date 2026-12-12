"""同じファイルを使う 2 つの景品の間で替える時、在庫が 0 でも断らず、在庫も動かさない（#571）。"""
import pytest

from app.models.file import File
from tests.test_pity_paid_124 import H, _activate, _gacha


@pytest.fixture(autouse=True)
def no_rate_limit(monkeypatch):
    from app.middleware import rate_limit as rl

    async def _allow(*a, **k):
        return None
    monkeypatch.setattr(rl, "check_rate_limit", _allow)


async def _stock_of(db_session, fid):
    db_session.expire_all()
    return (await db_session.get(File, fid)).stock_quantity


async def _text_file(client, h, pid, label):
    return (await client.post(f"/api/projects/{pid}/files/text", json={"label": label, "content": label}, headers=h)).json()["id"]


async def test_convert_between_prizes_sharing_file_at_stock_zero(client, db_session, test_user_token, test_project, test_target):
    h = H(test_user_token)
    pid, tid = test_project.id, test_target.id
    fid = await _text_file(client, h, pid, "x")
    sid, base, ids = await _gacha(client, h, pid, [("A", 1, fid), ("B", 0, fid)])
    await _activate(client, h, base)
    (await db_session.get(File, fid)).stock_quantity = 1
    await db_session.commit()
    d = await client.post(f"{base}/roll", json={"target_id": tid, "count": 1}, headers=h)
    assert d.status_code == 200, d.text
    assert await _stock_of(db_session, fid) == 0
    r = await client.post(f"/api/projects/{pid}/draws/d{d.json()['draw_id']}/convert",
                          json={"from_prize_id": ids["A"], "to_prize_id": ids["B"], "count": 1}, headers=h)
    assert r.status_code == 200, r.text
    assert await _stock_of(db_session, fid) == 0


async def test_convert_to_other_file_at_stock_zero_still_refused(client, db_session, test_user_token, test_project, test_target):
    h = H(test_user_token)
    pid, tid = test_project.id, test_target.id
    fx = await _text_file(client, h, pid, "x")
    fy = await _text_file(client, h, pid, "y")
    sid, base, ids = await _gacha(client, h, pid, [("A", 1, fx), ("B", 0, fy)])
    await _activate(client, h, base)
    (await db_session.get(File, fx)).stock_quantity = 1
    (await db_session.get(File, fy)).stock_quantity = 0
    await db_session.commit()
    d = await client.post(f"{base}/roll", json={"target_id": tid, "count": 1}, headers=h)
    assert d.status_code == 200, d.text
    r = await client.post(f"/api/projects/{pid}/draws/d{d.json()['draw_id']}/convert",
                          json={"from_prize_id": ids["A"], "to_prize_id": ids["B"], "count": 1}, headers=h)
    assert r.status_code == 409, r.text
    assert "在庫が足りません" in r.json()["detail"]
    assert await _stock_of(db_session, fx) == 0
    assert await _stock_of(db_session, fy) == 0
