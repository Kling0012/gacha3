"""#443: 引き切りの残りの回数に、ふだんの抽選で出ない景品（重み 0・確率 0%）を数えない。確率が全部 0 なら最後の景品に落とさない。"""
import pytest
from sqlalchemy import select

from app.models.gacha import GachaDraw


@pytest.fixture(autouse=True)
def no_rate_limit(monkeypatch):
    from app.middleware import rate_limit as rl

    async def _allow(*a, **k):
        return None
    monkeypatch.setattr(rl, "check_rate_limit", _allow)


async def _weight_set(client, h):
    pid = (await client.post("/api/projects", json={"name": "p"}, headers=h)).json()["id"]
    s = (await client.post(f"/api/projects/{pid}/gacha-sets", json={"name": "引切", "draw_mode": "exhaustible_target", "probability_mode": "weight", "pt_per_roll": 100}, headers=h)).json()
    base = f"/api/projects/{pid}/gacha-sets/{s['id']}"
    ids = {}
    for name, w in (("A", 1), ("B", 1), ("C", 0)):
        fid = (await client.post(f"/api/projects/{pid}/files/text", json={"label": name, "content": name}, headers=h)).json()["id"]
        ids[name] = (await client.post(f"{base}/prizes", json={"name": name, "weight": w, "file_id": fid}, headers=h)).json()["id"]
    assert (await client.post(f"{base}/activate", headers=h)).status_code == 200
    tid = (await client.post(f"/api/projects/{pid}/targets", json={"name": "そら"}, headers=h)).json()["id"]
    return pid, s["id"], base, tid, ids


async def test_zero_weight_prize_not_counted_as_remaining(client, db_session, test_user_token):
    h = {"Authorization": f"Bearer {test_user_token}"}
    pid, sid, base, tid, ids = await _weight_set(client, h)
    prog = (await client.get(f"{base}/progress?target_id={tid}", headers=h)).json()
    assert prog["remaining"] == 2
    r = await client.post(f"{base}/roll?detail=rolls", json={"target_id": tid, "count": 3}, headers=h)
    # 2 回分しか出ないので断る。何も記録しない（pt も取らない）
    assert r.status_code == 400, r.text
    assert "2 回" in r.json()["detail"]
    assert (await db_session.execute(select(GachaDraw).where(GachaDraw.gacha_set_id == sid))).first() is None
    r = await client.post(f"{base}/roll?detail=rolls", json={"target_id": tid, "count": 2}, headers=h)
    assert r.status_code == 200, r.text
    d = r.json()
    assert d["total_rolls"] == 2 and d["pt_spent"] == 200
    assert d["remaining_rolls"] == 0 and d["exhausted"] is True
    assert {x["prize_id"] for x in d["results"]} == {ids["A"], ids["B"]}
    assert (await client.get(f"{base}/progress?target_id={tid}", headers=h)).json()["remaining"] == 0
    # 重み 0 だけが残った後は引けない
    assert (await client.post(f"{base}/roll?detail=rolls", json={"target_id": tid, "count": 1}, headers=h)).status_code == 400


async def _fixed_set(client, h, draw_mode):
    pid = (await client.post("/api/projects", json={"name": "固定"}, headers=h)).json()["id"]
    hit = (await client.post(f"/api/projects/{pid}/tags", json={"name": "当たり", "sort_order": 2, "probability": 100}, headers=h)).json()["id"]
    zero = (await client.post(f"/api/projects/{pid}/tags", json={"name": "出ない", "sort_order": 1, "probability": 0}, headers=h)).json()["id"]
    s = (await client.post(f"/api/projects/{pid}/gacha-sets", json={"name": "固定", "draw_mode": draw_mode, "probability_mode": "fixed"}, headers=h)).json()
    base = f"/api/projects/{pid}/gacha-sets/{s['id']}"
    ids = {}
    for name, tag in (("A", hit), ("Z", zero)):
        fid = (await client.post(f"/api/projects/{pid}/files/text", json={"label": name, "content": name}, headers=h)).json()["id"]
        r = await client.post(f"{base}/prizes", json={"name": name, "weight": 1, "tag_id": tag, "file_id": fid}, headers=h)
        assert r.status_code in (200, 201), r.text
        ids[name] = r.json()["id"]
        ids["f" + name] = fid
    r = await client.post(f"{base}/activate", headers=h)
    assert r.status_code == 200, r.text
    tid = (await client.post(f"/api/projects/{pid}/targets", json={"name": "そら"}, headers=h)).json()["id"]
    return pid, base, tid, ids


async def test_fixed_zero_percent_left_is_refused(client, test_user_token):
    h = {"Authorization": f"Bearer {test_user_token}"}
    pid, base, tid, ids = await _fixed_set(client, h, "exhaustible_target")
    d = (await client.post(f"{base}/roll?detail=rolls", json={"target_id": tid, "count": 1}, headers=h)).json()
    assert [x["prize_id"] for x in d["results"]] == [ids["A"]]
    assert d["remaining_rolls"] == 0
    # 0% の景品だけが残った: 断られ、0% の景品は出ない
    r = await client.post(f"{base}/roll?detail=rolls", json={"target_id": tid, "count": 1}, headers=h)
    assert r.status_code == 400, r.text
    t = await client.post(f"{base}/test-roll", json={"target_id": tid, "count": 1}, headers=h)
    assert t.status_code == 400, t.text


async def test_fixed_zero_percent_never_drawn_when_others_out_of_stock(client, db_session, test_user_token):
    from app.models.file import File
    h = {"Authorization": f"Bearer {test_user_token}"}
    pid, base, tid, ids = await _fixed_set(client, h, "repeatable")
    f = await db_session.get(File, ids["fA"])
    f.stock_quantity = 0
    await db_session.commit()
    r = await client.post(f"{base}/roll?detail=rolls", json={"target_id": tid, "count": 3}, headers=h)
    # 在庫のある当たりが無いのは重みのガチャと同じ扱い（0 回、記録も pt も無し）。0% の景品は出ない
    assert r.status_code == 200, r.text
    assert r.json()["results"] == [] and r.json()["total_rolls"] == 0
