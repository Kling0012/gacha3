"""#582: 引いた回の景品を個数直しで 0 個にすると、そのガチャが「まだ引いていない」扱いになり、
引きの記録（メンバーを指す行）を持ったまま別のイベントへ移せる。移した後に元のイベントを消すと、
PostgreSQL では外部キーで 500 になる（ここでは SQLite の外部キーを有効にして同じ確かめ方をする）。"""
from sqlalchemy import text


async def _drawn_then_emptied(client, h):
    pa = (await client.post("/api/projects", json={"name": "A"}, headers=h)).json()["id"]
    pb = (await client.post("/api/projects", json={"name": "B"}, headers=h)).json()["id"]
    sid = (await client.post(f"/api/projects/{pa}/gacha-sets", json={"name": "通し", "draw_mode": "repeatable", "probability_mode": "weight"}, headers=h)).json()["id"]
    fid = (await client.post(f"/api/projects/{pa}/files/text", json={"label": "x", "content": "x"}, headers=h)).json()["id"]
    prize = (await client.post(f"/api/projects/{pa}/gacha-sets/{sid}/prizes", json={"name": "x", "weight": 1, "file_id": fid}, headers=h)).json()
    assert (await client.post(f"/api/projects/{pa}/gacha-sets/{sid}/activate", headers=h)).status_code == 200
    t = (await client.post(f"/api/projects/{pa}/targets", json={"name": "そら"}, headers=h)).json()
    r = (await client.post(f"/api/projects/{pa}/gacha-sets/{sid}/roll", json={"target_id": t["id"], "count": 1}, headers=h)).json()
    # 履歴の個数直しで、その回の景品を 0 個にする（記録は 1 回の引きとして残る）
    r2 = await client.post(f"/api/projects/{pa}/draws/d{r['draw_id']}/adjust", json={"prize_id": prize["id"], "count": 0}, headers=h)
    assert r2.status_code == 200, r2.text
    return pa, pb, sid, t, r["draw_id"]


async def test_emptied_draw_still_locks_move(client, test_user_token, db_session):
    h = {"Authorization": f"Bearer {test_user_token}"}
    pa, pb, sid, t, did = await _drawn_then_emptied(client, h)
    r = await client.post(f"/api/projects/{pa}/gacha-sets/bulk", json={"ids": [sid], "action": "move", "to_project_id": pb}, headers=h)
    assert r.status_code == 200, r.text
    # 引きの記録（そら＝イベント A のメンバー）があるガチャは移さないはず（#416 と同じ理由）
    assert r.json()["skipped"] == [sid], r.json()


async def test_delete_source_event_after_move(client, test_user_token, db_session):
    await db_session.execute(text("PRAGMA foreign_keys=ON"))  # PostgreSQL と同じく外部キーを確かめる
    h = {"Authorization": f"Bearer {test_user_token}"}
    pa, pb, sid, t, did = await _drawn_then_emptied(client, h)
    r = await client.post(f"/api/projects/{pa}/gacha-sets/bulk", json={"ids": [sid], "action": "move", "to_project_id": pb}, headers=h)
    assert r.json()["skipped"] == [sid], r.json()
    # 移さずに残るので、元のイベントは外部キーに当たらず消せる
    try:
        code = (await client.delete(f"/api/projects/{pa}", headers=h)).status_code
    except Exception as e:
        code = f"500 ({type(e).__name__}: {str(e).splitlines()[0][:100]})"
    assert code == 204, code
