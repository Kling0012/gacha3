"""履歴（#167、2026-11-22 軽量化）: 数は SQL で数え、一覧は 200 行まで＋続きは offset。1 人 1 万行でも速い。"""
import time


from app.models.gacha import GachaRoll


async def _big(client, h, pid, tid, count):
    s = (await client.post(f"/api/projects/{pid}/gacha-sets", json={"name": "大きい", "draw_mode": "repeatable", "probability_mode": "weight"}, headers=h)).json()
    base = f"/api/projects/{pid}/gacha-sets/{s['id']}"
    f = (await client.post(f"/api/projects/{pid}/files/text", json={"label": "しおり", "content": "x"}, headers=h)).json()
    await client.post(f"{base}/prizes", json={"name": "しおり", "weight": 9, "file_id": f["id"]}, headers=h)
    await client.post(f"{base}/prizes", json={"name": "ハズレ", "weight": 1, "is_lose": True, "lose_message": "また"}, headers=h)
    assert (await client.post(f"{base}/activate", headers=h)).status_code == 200
    if count:
        assert (await client.post(f"{base}/roll", json={"target_id": tid, "count": count}, headers=h)).status_code == 200
    return s["id"], base


async def test_10000_rows_summary_and_first_page_fast(client, test_user_token, test_project, test_target):
    h = {"Authorization": f"Bearer {test_user_token}"}
    sid, base = await _big(client, h, test_project.id, test_target.id, 10_000)
    tok = test_target.dl_token

    t0 = time.perf_counter()
    hist = (await client.get(f"/api/download/{tok}/gacha-history")).json()
    t_hist = time.perf_counter() - t0
    s = hist["sets"][0]
    assert s["total_rolls"] == 10_000 and s["wins"] + s["loses"] == 10_000 and s["loses"] > 0 and s["pity_count"] == 0
    assert len(s["rolls"]) == 200 and s["next_offset"] == 200
    assert [r["roll_number"] for r in s["rolls"]] == list(range(1, 201))
    assert set(s["rolls"][0]) == {"roll_number", "prize_name", "is_lose", "is_pity", "rolled_at"}

    t0 = time.perf_counter()
    sm = (await client.get(f"/api/projects/{test_project.id}/targets/{test_target.id}/gacha-summary?gacha_set_id={sid}", headers=h)).json()
    t_sum = time.perf_counter() - t0
    assert (sm["total_rolls"], sm["wins"], sm["loses"]) == (10_000, s["wins"], s["loses"])
    assert len(sm["rolls"]) == 200 and sm["next_offset"] == 200 and len(sm["file_ids"]) == 1
    assert t_hist < 0.5 and t_sum < 0.5, (t_hist, t_sum)

    # 続き
    nxt = (await client.get(f"/api/download/{tok}/gacha-history/rolls?gacha_set_id={sid}&offset=200")).json()
    assert [r["roll_number"] for r in nxt["rolls"]] == list(range(201, 401)) and nxt["next_offset"] == 400
    # タブ（ハズレだけ）をページで全部取ると、数と一致
    got, off = [], 0
    while off is not None:
        p = (await client.get(f"/api/download/{tok}/gacha-history/rolls?gacha_set_id={sid}&kind=lose&offset={off}&limit=500")).json()
        got += p["rolls"]; off = p["next_offset"]
    assert len(got) == s["loses"] and all(r["is_lose"] for r in got)
    assert [r["roll_number"] for r in got] == sorted(r["roll_number"] for r in got)


async def test_small_history_is_whole_as_before(client, test_user_token, test_project, test_target):
    h = {"Authorization": f"Bearer {test_user_token}"}
    sid, base = await _big(client, h, test_project.id, test_target.id, 30)
    s = (await client.get(f"/api/download/{test_target.dl_token}/gacha-history")).json()["sets"][0]
    assert len(s["rolls"]) == 30 == s["total_rolls"] and s["next_offset"] is None


def test_composite_index_on_model():
    idx = {i.name: [c.name for c in i.columns] for i in GachaRoll.__table__.indexes}
    assert idx.get("ix_gacha_rolls_set_target") == ["gacha_set_id", "target_id"]
