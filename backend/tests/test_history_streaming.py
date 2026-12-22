"""Regression and guard tests for streaming/windowed draw history and SQL new_prize_ids."""
from datetime import datetime, timedelta, timezone

import pytest

from app.models.file import File
from app.models.gacha import (
    GachaDraw,
    GachaPrize,
    GachaRoll,
    GachaSet,
    GachaSetStatus,
    GachaTargetTally,
    PrizeFileOverride,
)
from app.services import draw_edit, gacha_engine, roll_store


async def _make_set(db, project_id: int, user_id: int, name: str = "StreamSet"):
    f_a = File(
        project_id=project_id, owner_id=user_id, uploaded_by=user_id,
        filename=f"{name}_a.txt", original_name=f"{name}_a.txt",
        file_path=f"/tmp/{name}_a.txt", file_size=1, mime_type="text/plain", file_type="file",
    )
    f_b = File(
        project_id=project_id, owner_id=user_id, uploaded_by=user_id,
        filename=f"{name}_b.txt", original_name=f"{name}_b.txt",
        file_path=f"/tmp/{name}_b.txt", file_size=1, mime_type="text/plain", file_type="file",
    )
    f_override = File(
        project_id=project_id, owner_id=user_id, uploaded_by=user_id,
        filename=f"{name}_ov.txt", original_name=f"{name}_ov.txt",
        file_path=f"/tmp/{name}_ov.txt", file_size=1, mime_type="text/plain", file_type="file",
    )
    db.add_all([f_a, f_b, f_override])
    await db.flush()

    gs = GachaSet(
        project_id=project_id, name=name, draw_mode="repeatable",
        probability_mode="weight", status=GachaSetStatus.ACTIVE.value,
    )
    db.add(gs)
    await db.flush()

    p_win_a = GachaPrize(gacha_set_id=gs.id, name="WinA", weight=5, file_id=f_a.id, is_lose=False)
    p_win_b = GachaPrize(gacha_set_id=gs.id, name="WinB", weight=3, file_id=f_b.id, is_lose=False)
    p_win_a_shared = GachaPrize(gacha_set_id=gs.id, name="WinAShared", weight=2, file_id=f_a.id, is_lose=False)
    p_lose = GachaPrize(gacha_set_id=gs.id, name="Lose", weight=2, is_lose=True)
    db.add_all([p_win_a, p_win_b, p_win_a_shared, p_lose])
    await db.flush()
    return gs, {"a": p_win_a, "b": p_win_b, "a2": p_win_a_shared, "lose": p_lose}, {"a": f_a, "b": f_b, "ov": f_override}


async def _collect_all_pages(db, target_id: int, gacha_set_id: int, kind: str, limit: int, with_file: bool = False):
    out = []
    offset = 0
    while offset is not None:
        page, offset = await gacha_engine.history_rolls_page(
            db, target_id, gacha_set_id, kind=kind, offset=offset, limit=limit, with_file=with_file
        )
        out.extend(page)
    return out


async def test_mixed_legacy_and_compact_interleaving_and_file_override(db_session, test_user, test_project, test_target):
    gs, prizes, files = await _make_set(db_session, test_project.id, test_user.id, "Mixed")
    t0 = datetime(2026, 2, 1, tzinfo=timezone.utc)

    # Override WinA's file for this target
    db_session.add(PrizeFileOverride(gacha_prize_id=prizes["a"].id, target_id=test_target.id, file_id=files["ov"].id))

    # Legacy rolls at roll numbers 1, 3, 5 (and a duplicate roll_number=4 to verify tie-break source_rank 0 < 1)
    db_session.add_all([
        GachaRoll(gacha_set_id=gs.id, target_id=test_target.id, gacha_prize_id=prizes["a"].id, roll_number=1, is_pity=False, rolled_at=t0),
        GachaRoll(gacha_set_id=gs.id, target_id=test_target.id, gacha_prize_id=prizes["lose"].id, roll_number=3, is_pity=False, rolled_at=t0 + timedelta(seconds=1)),
        GachaRoll(gacha_set_id=gs.id, target_id=test_target.id, gacha_prize_id=prizes["a"].id, roll_number=4, is_pity=True, rolled_at=t0 + timedelta(seconds=2)),
        GachaRoll(gacha_set_id=gs.id, target_id=test_target.id, gacha_prize_id=prizes["b"].id, roll_number=5, is_pity=False, rolled_at=t0 + timedelta(seconds=3)),
        # Voided legacy roll must be ignored
        GachaRoll(gacha_set_id=gs.id, target_id=test_target.id, gacha_prize_id=prizes["b"].id, roll_number=2, is_pity=False, rolled_at=t0, voided_at=t0),
    ])

    # Compact draws at roll numbers 2, 4, 6..8
    await roll_store.write_draw(
        db_session, gacha_set_id=gs.id, target_id=test_target.id, created_at=t0 + timedelta(seconds=4),
        rolls=[
            {"gacha_prize_id": prizes["b"].id, "roll_number": 2, "is_pity": False, "is_free_draw": False, "is_comp": False, "pt_spent": 0},
            {"gacha_prize_id": prizes["b"].id, "roll_number": 4, "is_pity": False, "is_free_draw": False, "is_comp": False, "pt_spent": 0},
        ],
    )
    await roll_store.write_draw(
        db_session, gacha_set_id=gs.id, target_id=test_target.id, created_at=t0 + timedelta(seconds=5),
        rolls=[
            {"gacha_prize_id": prizes["lose"].id, "roll_number": 6, "is_pity": False, "is_free_draw": False, "is_comp": False, "pt_spent": 0},
            {"gacha_prize_id": prizes["a"].id, "roll_number": 7, "is_pity": True, "is_free_draw": False, "is_comp": False, "pt_spent": 0},
            {"gacha_prize_id": prizes["b"].id, "roll_number": 8, "is_pity": False, "is_free_draw": False, "is_comp": False, "pt_spent": 0},
        ],
    )
    # Voided compact draw must be ignored
    voided_draw = await roll_store.write_draw(
        db_session, gacha_set_id=gs.id, target_id=test_target.id, created_at=t0 + timedelta(seconds=6),
        rolls=[{"gacha_prize_id": prizes["a"].id, "roll_number": 9, "is_pity": True, "is_free_draw": False, "is_comp": False, "pt_spent": 0}],
    )
    voided_draw.voided_at = t0 + timedelta(seconds=7)
    await db_session.commit()

    # Small page size forces multiple pages across legacy + compact boundaries
    all_rows = await _collect_all_pages(db_session, test_target.id, gs.id, kind="all", limit=3, with_file=True)
    assert [(r["roll_number"], r["prize_name"], r["file_id"]) for r in all_rows] == [
        (1, "WinA", files["ov"].id),
        (2, "WinB", files["b"].id),
        (3, "Lose", None),
        # At roll_number=4, legacy (WinA, source_rank=0) precedes compact (WinB, source_rank=1)
        (4, "WinA", files["ov"].id),
        (4, "WinB", files["b"].id),
        (5, "WinB", files["b"].id),
        (6, "Lose", None),
        (7, "WinA", files["ov"].id),
        (8, "WinB", files["b"].id),
    ]

    # Verify all four kind filters
    win_rows = await _collect_all_pages(db_session, test_target.id, gs.id, kind="win", limit=2)
    assert [r["roll_number"] for r in win_rows] == [1, 2, 4, 4, 5, 7, 8]
    assert all(not r["is_lose"] for r in win_rows)

    lose_rows = await _collect_all_pages(db_session, test_target.id, gs.id, kind="lose", limit=1)
    assert [r["roll_number"] for r in lose_rows] == [3, 6]
    assert all(r["is_lose"] for r in lose_rows)

    pity_rows = await _collect_all_pages(db_session, test_target.id, gs.id, kind="pity", limit=1)
    assert [r["roll_number"] for r in pity_rows] == [4, 7]
    assert all(r["is_pity"] for r in pity_rows)


async def test_adjusted_draw_with_non_contiguous_seq_r_interleaves_correctly(db_session, test_user, test_project, test_target):
    gs, prizes, _ = await _make_set(db_session, test_project.id, test_user.id, "Adjusted")
    t0 = datetime(2026, 3, 1, tzinfo=timezone.utc)

    # Draw 1: rolls 1..5 (WinA)
    d1 = await roll_store.write_draw(
        db_session, gacha_set_id=gs.id, target_id=test_target.id, created_at=t0,
        rolls=[{"gacha_prize_id": prizes["a"].id, "roll_number": k, "is_pity": False, "is_free_draw": False, "is_comp": False, "pt_spent": 0} for k in range(1, 6)],
    )
    # Draw 2: rolls 6..10 (WinB)
    await roll_store.write_draw(
        db_session, gacha_set_id=gs.id, target_id=test_target.id, created_at=t0 + timedelta(seconds=1),
        rolls=[{"gacha_prize_id": prizes["b"].id, "roll_number": k, "is_pity": False, "is_free_draw": False, "is_comp": False, "pt_spent": 0} for k in range(6, 11)],
    )
    # Draw 3: rolls 11..15 (Lose)
    await roll_store.write_draw(
        db_session, gacha_set_id=gs.id, target_id=test_target.id, created_at=t0 + timedelta(seconds=2),
        rolls=[{"gacha_prize_id": prizes["lose"].id, "roll_number": k, "is_pity": False, "is_free_draw": False, "is_comp": False, "pt_spent": 0} for k in range(11, 16)],
    )
    await db_session.commit()

    # Adjust Draw 1 to add 2 WinA rolls -> appended at roll_number 16, 17 -> seq["r"] = [1, 2, 3, 4, 5, 16, 17]
    await draw_edit.adjust(db_session, test_project.id, f"d{d1.id}", test_user.id, prizes["a"].id, 7)
    await db_session.commit()
    await db_session.refresh(d1)
    assert d1.seq.get("r") == [1, 2, 3, 4, 5, 16, 17]

    # Across page sizes 4, 6, 10, the ordering must be strictly 1..17 without dropping Draw 2 or Draw 3
    for page_limit in (4, 6, 10):
        all_rows = await _collect_all_pages(db_session, test_target.id, gs.id, kind="all", limit=page_limit)
        assert [r["roll_number"] for r in all_rows] == list(range(1, 18))
        assert [r["prize_name"] for r in all_rows] == (
            ["WinA"] * 5 + ["WinB"] * 5 + ["Lose"] * 5 + ["WinA"] * 2
        )

    # Filtered win tab must still include Draw 2's WinB rolls (6..10) before Draw 1's appended WinA (16, 17)
    win_rows = await _collect_all_pages(db_session, test_target.id, gs.id, kind="win", limit=5)
    assert [(r["roll_number"], r["prize_name"]) for r in win_rows] == (
        [(k, "WinA") for k in range(1, 6)]
        + [(k, "WinB") for k in range(6, 11)]
        + [(16, "WinA"), (17, "WinA")]
    )


async def test_guard_history_does_not_call_expand_or_load_full_history(
    db_session, test_user, test_project, test_target, monkeypatch
):
    gs, prizes, _ = await _make_set(db_session, test_project.id, test_user.id, "GuardSet")
    t0 = datetime(2026, 4, 1, tzinfo=timezone.utc)

    # 20 draws x 100 rolls = 2,000 rolls. Only draws 5 and 15 have pity; only even draws have loses.
    rn = 1
    for d_idx in range(20):
        rolls = []
        for k in range(100):
            is_pity = d_idx in (5, 15) and k == 50
            if d_idx % 2 == 0 and k % 10 == 0 and not is_pity:
                pid_ = prizes["lose"].id
            else:
                pid_ = prizes["a"].id
            rolls.append({
                "gacha_prize_id": pid_, "roll_number": rn, "is_pity": is_pity,
                "is_free_draw": False, "is_comp": False, "pt_spent": 0,
            })
            rn += 1
        await roll_store.write_draw(
            db_session, gacha_set_id=gs.id, target_id=test_target.id,
            rolls=rolls, created_at=t0 + timedelta(seconds=d_idx),
        )
    await db_session.commit()

    # Guard 1: roll_store.expand must NEVER be called by history_rolls_page or get_all_gacha_history_for_target
    def forbid_expand(*args, **kwargs):
        raise AssertionError("roll_store.expand must not be called during history pagination")

    monkeypatch.setattr(roll_store, "expand", forbid_expand)

    # Guard 2: count yielded RollViews from roll_store.iter_expand
    orig_iter = roll_store.iter_expand
    yielded = 0

    def counting_iter(draw):
        nonlocal yielded
        for r in orig_iter(draw):
            yielded += 1
            yield r

    monkeypatch.setattr(roll_store, "iter_expand", counting_iter)

    # kind=all, offset=0, limit=50 -> must yield at most offset + limit + 1 = 51 rolls (not 2,000)
    yielded = 0
    rows, nxt = await gacha_engine.history_rolls_page(db_session, test_target.id, gs.id, kind="all", offset=0, limit=50)
    assert len(rows) == 50 and nxt == 50
    assert [r["roll_number"] for r in rows] == list(range(1, 51))
    assert yielded <= 51, f"Expected O(limit) yielded rolls, got {yielded}"

    # kind=pity -> only 2 draws have pity (200 rolls total across those 2 draws; 18 draws skipped before loading seq)
    yielded = 0
    pity_rows, pity_nxt = await gacha_engine.history_rolls_page(db_session, test_target.id, gs.id, kind="pity", offset=0, limit=50)
    assert len(pity_rows) == 2 and pity_nxt is None
    assert [r["roll_number"] for r in pity_rows] == [551, 1551]
    assert yielded <= 200, f"Expected non-pity draws to be skipped, got {yielded} yielded rolls"

    # kind=lose, offset=0, limit=15 -> only even draws have loses (10 loses per even draw), stops after 2 even draws
    yielded = 0
    lose_rows, lose_nxt = await gacha_engine.history_rolls_page(db_session, test_target.id, gs.id, kind="lose", offset=0, limit=15)
    assert len(lose_rows) == 15 and lose_nxt == 15
    assert yielded <= 200, f"Expected bounded lose expansion, got {yielded}"

    # get_all_gacha_history_for_target also stays bounded
    yielded = 0
    hist = await gacha_engine.get_all_gacha_history_for_target(db_session, test_target.id, limit=50)
    assert len(hist) == 1 and hist[0]["total_rolls"] == 2000 and len(hist[0]["rolls"]) == 50
    assert yielded <= 51, f"Expected O(limit) yielded rolls, got {yielded}"


async def test_new_prize_ids_sql_semantics_and_guard(
    db_session, test_user, test_project, test_target, monkeypatch
):
    gs, prizes, _ = await _make_set(db_session, test_project.id, test_user.id, "NewPrizeSQL")
    t0 = datetime(2026, 5, 1, tzinfo=timezone.utc)

    # Guard: roll_store.rolls_for must NEVER be called by draw_edit.new_prize_ids
    async def forbid_rolls_for(*args, **kwargs):
        raise AssertionError("roll_store.rolls_for must not be called by draw_edit.new_prize_ids")

    monkeypatch.setattr(roll_store, "rolls_for", forbid_rolls_for)

    # 1. Same-timestamp tie-break: legacy roll (source_rank=0) precedes compact draw (source_rank=1)
    legacy_r1 = GachaRoll(
        gacha_set_id=gs.id, target_id=test_target.id, gacha_prize_id=prizes["a"].id,
        roll_number=1, is_pity=False, rolled_at=t0,
    )
    db_session.add(legacy_r1)
    await db_session.flush()

    d_same_ts = await roll_store.write_draw(
        db_session, gacha_set_id=gs.id, target_id=test_target.id, created_at=t0,
        rolls=[
            # WinA2 shares file with WinA (already owned by legacy_r1 at same timestamp!) -> NOT new
            {"gacha_prize_id": prizes["a2"].id, "roll_number": 2, "is_pity": False, "is_free_draw": False, "is_comp": False, "pt_spent": 0},
            # WinB -> NEW
            {"gacha_prize_id": prizes["b"].id, "roll_number": 3, "is_pity": False, "is_free_draw": False, "is_comp": False, "pt_spent": 0},
            # Lose -> ignored
            {"gacha_prize_id": prizes["lose"].id, "roll_number": 4, "is_pity": False, "is_free_draw": False, "is_comp": False, "pt_spent": 0},
        ],
    )

    # 2. Same-timestamp compact vs compact: lower draw.id precedes higher draw.id
    d_same_ts_2 = await roll_store.write_draw(
        db_session, gacha_set_id=gs.id, target_id=test_target.id, created_at=t0,
        rolls=[
            {"gacha_prize_id": prizes["b"].id, "roll_number": 5, "is_pity": False, "is_free_draw": False, "is_comp": False, "pt_spent": 0},
        ],
    )

    # 3. Voided draw must return empty set
    d_voided = await roll_store.write_draw(
        db_session, gacha_set_id=gs.id, target_id=test_target.id, created_at=t0 + timedelta(seconds=10),
        rolls=[{"gacha_prize_id": prizes["b"].id, "roll_number": 6, "is_pity": False, "is_free_draw": False, "is_comp": False, "pt_spent": 0}],
    )
    d_voided.voided_at = t0 + timedelta(seconds=11)

    # 4. Legacy GachaDraw (seq=None) with multiple GachaRoll rows
    d_legacy_draw = GachaDraw(gacha_set_id=gs.id, target_id=test_target.id, created_at=t0 - timedelta(seconds=10))
    db_session.add(d_legacy_draw)
    await db_session.flush()
    db_session.add(GachaRoll(
        gacha_set_id=gs.id, target_id=test_target.id, gacha_prize_id=prizes["a"].id,
        roll_number=0, is_pity=False, rolled_at=t0 - timedelta(seconds=10), draw_id=d_legacy_draw.id,
    ))
    await db_session.commit()

    assert await draw_edit.new_prize_ids(db_session, test_project.id, f"d{d_legacy_draw.id}") == {prizes["a"].id}
    # legacy_r1 is after d_legacy_draw, so WinA is already owned
    assert await draw_edit.new_prize_ids(db_session, test_project.id, f"r{legacy_r1.id}") == set()
    # d_same_ts sees legacy_r1 (same timestamp, source_rank 0 < 1) -> WinA2 not new, WinB is new
    assert await draw_edit.new_prize_ids(db_session, test_project.id, f"d{d_same_ts.id}") == {prizes["b"].id}
    # d_same_ts_2 sees d_same_ts (same timestamp, lower draw.id) -> WinB not new
    assert await draw_edit.new_prize_ids(db_session, test_project.id, f"d{d_same_ts_2.id}") == set()
    # Voided draw returns empty set
    assert await draw_edit.new_prize_ids(db_session, test_project.id, f"d{d_voided.id}") == set()

    # 5. GachaTargetTally starting prize makes WinB already owned even for d_same_ts
    db_session.add(GachaTargetTally(gacha_set_id=gs.id, target_id=test_target.id, prizes={str(prizes["b"].id): 1}))
    await db_session.commit()
    assert await draw_edit.new_prize_ids(db_session, test_project.id, f"d{d_same_ts.id}") == set()


async def test_download_endpoint_streams_filtered_pages(client, test_user_token, test_project, test_target, db_session):
    h = {"Authorization": f"Bearer {test_user_token}"}
    s = (await client.post(
        f"/api/projects/{test_project.id}/gacha-sets",
        json={"name": "HTTPStream", "draw_mode": "repeatable", "probability_mode": "weight"},
        headers=h,
    )).json()
    base = f"/api/projects/{test_project.id}/gacha-sets/{s['id']}"
    f = (await client.post(f"/api/projects/{test_project.id}/files/text", json={"label": "A", "content": "a"}, headers=h)).json()
    p_win = (await client.post(f"{base}/prizes", json={"name": "Win", "weight": 1, "file_id": f["id"]}, headers=h)).json()
    p_lose = (await client.post(f"{base}/prizes", json={"name": "Lose", "weight": 1, "is_lose": True}, headers=h)).json()
    assert (await client.post(f"{base}/activate", headers=h)).status_code == 200

    t0 = datetime(2026, 6, 1, tzinfo=timezone.utc)
    await roll_store.write_draw(
        db_session, gacha_set_id=s["id"], target_id=test_target.id, created_at=t0,
        rolls=[
            {"gacha_prize_id": p_win["id"], "roll_number": 1, "is_pity": False, "is_free_draw": False, "is_comp": False, "pt_spent": 0},
            {"gacha_prize_id": p_lose["id"], "roll_number": 2, "is_pity": False, "is_free_draw": False, "is_comp": False, "pt_spent": 0},
            {"gacha_prize_id": p_win["id"], "roll_number": 3, "is_pity": True, "is_free_draw": False, "is_comp": False, "pt_spent": 0},
        ],
    )
    await db_session.commit()

    tok = test_target.dl_token
    hist = (await client.get(f"/api/download/{tok}/gacha-history")).json()
    assert len(hist["sets"]) == 1
    assert hist["sets"][0]["total_rolls"] == 3
    assert [r["roll_number"] for r in hist["sets"][0]["rolls"]] == [1, 2, 3]

    for kind, expected_rns in (("all", [1, 2, 3]), ("win", [1, 3]), ("lose", [2]), ("pity", [3])):
        res = (await client.get(f"/api/download/{tok}/gacha-history/rolls?gacha_set_id={s['id']}&kind={kind}&limit=10")).json()
        assert [r["roll_number"] for r in res["rolls"]] == expected_rns
        assert res["next_offset"] is None
