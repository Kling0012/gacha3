"""履歴の絞り込みの参加者一覧 GET /gacha-history/targets（2026-11-24 pon の総合確認で 500）:
Target を丸ごと DISTINCT していて、JSON の列 common_files を含むので Postgres で
「could not identify an equality operator for type json」になっていた。試験の DB（SQLite）では落ちないので、
送られる SQL の DISTINCT に JSON の列が入らないことと、結果が重ならないことを確かめる。"""
from sqlalchemy import event
from sqlalchemy.engine import Engine


async def test_history_targets_distinct_without_json_column(client, test_user_token):
    h = {"Authorization": f"Bearer {test_user_token}"}
    pid = (await client.post("/api/projects", json={"name": "絞り込み"}, headers=h)).json()["id"]
    sid = (await client.post(f"/api/projects/{pid}/gacha-sets", json={"name": "通常", "draw_mode": "repeatable", "probability_mode": "weight"}, headers=h)).json()["id"]
    fid = (await client.post(f"/api/projects/{pid}/files/text", json={"label": "当たり", "content": "x"}, headers=h)).json()["id"]
    await client.post(f"/api/projects/{pid}/gacha-sets/{sid}/prizes", json={"name": "当たり", "weight": 1, "file_id": fid}, headers=h)
    await client.post(f"/api/projects/{pid}/gacha-sets/{sid}/activate", headers=h)
    a = (await client.post(f"/api/projects/{pid}/targets", json={"name": "あおい"}, headers=h)).json()
    b = (await client.post(f"/api/projects/{pid}/targets", json={"name": "いろは"}, headers=h)).json()
    for t in (a, a, b):
        r = await client.post(f"/api/projects/{pid}/gacha-sets/{sid}/roll", json={"target_id": t["id"], "count": 2}, headers=h)
        assert r.status_code == 200, r.text

    seen = []
    def grab(conn, cursor, statement, params, context, executemany):
        seen.append(statement)
    event.listen(Engine, "before_cursor_execute", grab)
    try:
        r = await client.get(f"/api/projects/{pid}/gacha-history/targets", headers=h)
    finally:
        event.remove(Engine, "before_cursor_execute", grab)
    assert r.status_code == 200, r.text
    assert [x["name"] for x in r.json()["items"]] == ["あおい", "いろは"]
    distinct = [s for s in seen if "DISTINCT" in s.upper()]
    assert distinct and not any("common_files" in s for s in distinct)
