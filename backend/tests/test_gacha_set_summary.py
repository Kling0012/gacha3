"""Regression tests for GET /gacha-sets?view=summary and GET /gacha-sets/copy-sources."""
from sqlalchemy import event, update

from app.models.gacha import GachaSet
from app.models.project import Project


def _h(token: str) -> dict:
    return {"Authorization": f"Bearer {token}"}


async def _create_project(client, h, name: str) -> int:
    r = await client.post("/api/projects", json={"name": name}, headers=h)
    assert r.status_code == 201, r.text
    return r.json()["id"]


async def _create_set(client, h, pid: int, name: str, draw_mode: str = "repeatable", pt_per_roll: int | None = 300) -> int:
    r = await client.post(
        f"/api/projects/{pid}/gacha-sets",
        json={"name": name, "draw_mode": draw_mode, "probability_mode": "weight", "pt_per_roll": pt_per_roll},
        headers=h,
    )
    assert r.status_code == 201, r.text
    return r.json()["id"]


async def _add_prize(client, h, pid: int, sid: int, name: str, *, is_lose: bool = False, weight: int = 10) -> int:
    body = {"name": name, "weight": weight, "is_lose": is_lose}
    if is_lose:
        body["lose_message"] = "ハズレ"
    r = await client.post(f"/api/projects/{pid}/gacha-sets/{sid}/prizes", json=body, headers=h)
    assert r.status_code == 201, r.text
    return r.json()["id"]


async def test_summary_matches_full_and_skips_heavy_queries(client, test_user_token, test_other_user_token, test_project, db_session):
    h, pid = _h(test_user_token), test_project.id

    s_empty = await _create_set(client, h, pid, "空ガチャ", draw_mode="repeatable", pt_per_roll=None)
    s_lose_only = await _create_set(client, h, pid, "ハズレのみ", draw_mode="exhaustible_target", pt_per_roll=500)
    await _add_prize(client, h, pid, s_lose_only, "ハズレ1", is_lose=True)
    await _add_prize(client, h, pid, s_lose_only, "ハズレ2", is_lose=True)

    s_mixed = await _create_set(client, h, pid, "本番ガチャ", draw_mode="repeatable", pt_per_roll=300)
    await _add_prize(client, h, pid, s_mixed, "当たりA", is_lose=False, weight=10)
    await _add_prize(client, h, pid, s_mixed, "当たりB", is_lose=False, weight=20)
    await _add_prize(client, h, pid, s_mixed, "ハズレC", is_lose=True, weight=30)

    s_dist = await _create_set(client, h, pid, "終了ガチャ", draw_mode="exhaustible_set", pt_per_roll=100)
    await _add_prize(client, h, pid, s_dist, "当たりD", is_lose=False, weight=10)

    # Activate s_mixed and roll twice for a target so roll_count & last_rolled_at are populated
    r = await client.post(f"/api/projects/{pid}/gacha-sets/{s_mixed}/activate", headers=h)
    assert r.status_code == 200, r.text
    t = await client.post(f"/api/projects/{pid}/targets", json={"name": "リスナー1"}, headers=h)
    assert t.status_code == 201, t.text
    tid = t.json()["id"]
    roll_r = await client.post(f"/api/projects/{pid}/gacha-sets/{s_mixed}/roll", json={"target_id": tid, "count": 5}, headers=h)
    assert roll_r.status_code == 200, roll_r.text

    # Mark s_dist as distributed and set custom sort_order
    await db_session.execute(update(GachaSet).where(GachaSet.id == s_dist).values(status="distributed"))
    await db_session.commit()
    ord_r = await client.put(
        f"/api/projects/{pid}/gacha-sets/order",
        json={"ids": [s_mixed, s_dist, s_lose_only, s_empty]},
        headers=h,
    )
    assert ord_r.status_code == 200, ord_r.text

    # Compare full vs summary for include_distributed=true and false
    for inc in ("true", "false"):
        full_r = await client.get(
            f"/api/projects/{pid}/gacha-sets",
            params={"include_distributed": inc, "view": "full"},
            headers=h,
        )
        assert full_r.status_code == 200, full_r.text
        full_data = full_r.json()

        sql_log: list[str] = []
        sync_engine = db_session.bind.sync_engine

        def _capture(_conn, _cursor, statement, _params, _context, _executemany):
            sql_log.append(statement)

        event.listen(sync_engine, "before_cursor_execute", _capture)
        try:
            sum_r = await client.get(
                f"/api/projects/{pid}/gacha-sets",
                params={"include_distributed": inc, "view": "summary"},
                headers=h,
            )
        finally:
            event.remove(sync_engine, "before_cursor_execute", _capture)

        assert sum_r.status_code == 200, sum_r.text
        sum_data = sum_r.json()

        # Verify zero dup_stats, zero prize row-loading SELECTs, and zero sets_with_rolls tallies queries
        joined_sql = "\n".join(sql_log)
        assert "dup_lines" not in joined_sql, f"dup_stats query leaked into summary path:\n{joined_sql}"
        assert "duplicate_count" not in joined_sql, f"duplicate_count leaked into summary path:\n{joined_sql}"
        assert "gacha_target_tallies" not in joined_sql, f"sets_with_rolls leaked into summary path:\n{joined_sql}"
        for stmt in sql_log:
            # Grouped prize count subquery is allowed, but ORM selectin row loading of gacha_prizes is not
            assert "FROM gacha_prizes \nWHERE gacha_prizes.gacha_set_id IN" not in stmt, stmt
            assert "SELECT gacha_prizes.id" not in stmt, stmt

        # Parity checks: total, status_counts, order, roll_count, last_rolled_at, prize_count, win_prize_count
        assert sum_data["total"] == full_data["total"]
        assert sum_data["status_counts"] == full_data["status_counts"]
        assert len(sum_data["items"]) == len(full_data["items"])

        expected_keys = {
            "id", "project_id", "name", "status", "draw_mode", "pt_per_roll",
            "sort_order", "created_at", "roll_count", "last_rolled_at",
            "prize_count", "win_prize_count",
        }
        for s_item, f_item in zip(sum_data["items"], full_data["items"]):
            assert set(s_item.keys()) == expected_keys
            assert s_item["id"] == f_item["id"]
            assert s_item["project_id"] == f_item["project_id"]
            assert s_item["name"] == f_item["name"]
            assert s_item["status"] == f_item["status"]
            assert s_item["draw_mode"] == f_item["draw_mode"]
            assert s_item["pt_per_roll"] == f_item["pt_per_roll"]
            assert s_item["sort_order"] == f_item["sort_order"]
            assert s_item["created_at"] == f_item["created_at"]
            assert s_item["roll_count"] == f_item["roll_count"]
            assert s_item["last_rolled_at"] == f_item["last_rolled_at"]
            assert s_item["prize_count"] == len(f_item["prizes"])
            assert s_item["win_prize_count"] == sum(1 for p in f_item["prizes"] if not p["is_lose"])

    # Verify exact counts on each set
    by_id = {x["id"]: x for x in sum_data["items"]}
    # Last loop iteration was inc="false" (excludes s_dist)
    assert s_dist not in by_id
    assert (by_id[s_empty]["prize_count"], by_id[s_empty]["win_prize_count"], by_id[s_empty]["roll_count"]) == (0, 0, 0)
    assert (by_id[s_lose_only]["prize_count"], by_id[s_lose_only]["win_prize_count"]) == (2, 0)
    assert (by_id[s_mixed]["prize_count"], by_id[s_mixed]["win_prize_count"], by_id[s_mixed]["roll_count"]) == (3, 2, 5)

    # Authorization & validation
    forbid = await client.get(f"/api/projects/{pid}/gacha-sets", params={"view": "summary"}, headers=_h(test_other_user_token))
    assert forbid.status_code == 403
    bad = await client.get(f"/api/projects/{pid}/gacha-sets", params={"view": "invalid"}, headers=h)
    assert bad.status_code == 422


async def test_copy_sources_ordering_counts_and_authorization(client, test_user_token, test_other_user_token, test_project, db_session):
    h, pid1 = _h(test_user_token), test_project.id
    h_other = _h(test_other_user_token)

    # Second owned project
    pid2 = await _create_project(client, h, "夏のイベント")
    # Solo project (must be excluded from copy-sources list and rejected as target pid)
    pid_solo = await _create_project(client, h, "単体置き場")
    await _create_set(client, h, pid_solo, "単体ガチャ")
    await db_session.execute(update(Project).where(Project.id == pid_solo).values(is_solo=True))
    await db_session.commit()

    # Other user's project (must be excluded)
    pid_other = await _create_project(client, h_other, "他人のイベント")
    await _create_set(client, h_other, pid_other, "他人のガチャ")

    # Sets in pid1 (current) and pid2 (other owned)
    s1a = await _create_set(client, h, pid1, "現在A", draw_mode="repeatable")
    s1b = await _create_set(client, h, pid1, "現在B", draw_mode="exhaustible_set")
    await _add_prize(client, h, pid1, s1a, "景品1", is_lose=False)
    await _add_prize(client, h, pid1, s1a, "ハズレ1", is_lose=True)
    # Reorder pid1 so s1b comes before s1a
    assert (await client.put(f"/api/projects/{pid1}/gacha-sets/order", json={"ids": [s1b, s1a]}, headers=h)).status_code == 200

    s2a = await _create_set(client, h, pid2, "別イベントA", draw_mode="exhaustible_target")
    await _add_prize(client, h, pid2, s2a, "景品X", is_lose=False)
    await _add_prize(client, h, pid2, s2a, "景品Y", is_lose=False)
    await _add_prize(client, h, pid2, s2a, "景品Z", is_lose=True)

    # Capture SQL for copy-sources
    sql_log: list[str] = []
    sync_engine = db_session.bind.sync_engine

    def _capture(_conn, _cursor, statement, _params, _context, _executemany):
        sql_log.append(statement)

    event.listen(sync_engine, "before_cursor_execute", _capture)
    try:
        r = await client.get(f"/api/projects/{pid1}/gacha-sets/copy-sources", headers=h)
    finally:
        event.remove(sync_engine, "before_cursor_execute", _capture)

    assert r.status_code == 200, r.text
    items = r.json()["items"]
    assert [(x["id"], x["name"], x["project_id"], x["project_name"], x["draw_mode"], x["prize_count"]) for x in items] == [
        (s1b, "現在B", pid1, test_project.name, "exhaustible_set", 0),
        (s1a, "現在A", pid1, test_project.name, "repeatable", 2),
        (s2a, "別イベントA", pid2, "夏のイベント", "exhaustible_target", 3),
    ]

    # When called from pid2, pid2 sets come first
    r2 = await client.get(f"/api/projects/{pid2}/gacha-sets/copy-sources", headers=h)
    assert r2.status_code == 200, r2.text
    assert [x["id"] for x in r2.json()["items"]] == [s2a, s1b, s1a]

    # SQL check: no dup_stats, no ORM prize row loading
    joined_sql = "\n".join(sql_log)
    assert "dup_lines" not in joined_sql
    assert "SELECT gacha_prizes.id" not in joined_sql

    # Unauthorized / solo / non-existent project -> 404
    assert (await client.get(f"/api/projects/{pid1}/gacha-sets/copy-sources", headers=h_other)).status_code in (403, 404)
    assert (await client.get(f"/api/projects/{pid_solo}/gacha-sets/copy-sources", headers=h)).status_code in (403, 404)
    assert (await client.get("/api/projects/999999/gacha-sets/copy-sources", headers=h)).status_code in (403, 404)
