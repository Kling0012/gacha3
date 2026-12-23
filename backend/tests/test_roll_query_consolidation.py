"""Regression tests for consolidated roll reads, single-commit writes, and mixed-store parity."""
from datetime import datetime, timedelta, timezone

import pytest
from httpx import AsyncClient
from sqlalchemy import event, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.distribution import Distribution
from app.models.file import File
from app.models.gacha import (
    DrawMode,
    GachaDraw,
    GachaDrawItem,
    GachaPityGrant,
    GachaPrize,
    GachaRoll,
    GachaSet,
    GachaSetStatus,
    GachaTargetTally,
)
from app.models.listener import Listener, ListenerPtEntry
from app.models.prize_tag import PrizeTag
from app.models.project import Project
from app.models.target import Target
from app.models.user import User
from app.services import gacha_engine, roll_store
from app.services.project import touch_project_used


def _attach_sql_counter(db_session: AsyncSession):
    """Attach SQLAlchemy before_cursor_execute and commit listeners to count queries."""
    sync_engine = db_session.get_bind()
    stmts: list[str] = []
    commits: list[int] = []

    def on_exec(conn, cursor, statement, parameters, context, executemany):
        stmts.append(statement)

    def on_commit(conn):
        commits.append(1)

    event.listen(sync_engine, "before_cursor_execute", on_exec)
    event.listen(sync_engine, "commit", on_commit)

    def detach():
        event.remove(sync_engine, "before_cursor_execute", on_exec)
        event.remove(sync_engine, "commit", on_commit)

    return stmts, commits, detach


async def _seed_roll_benchmark_fixture(db: AsyncSession, owner: User):
    """Create project, listener, target, balance, file, tag, and gacha sets for query counting."""
    project = Project(
        name="Perf Event",
        created_by=owner.id,
        last_used_at=datetime.now(timezone.utc),
    )
    db.add(project)
    await db.flush()

    listener = Listener(owner_id=owner.id, name="Listener A", name_key="listener a", dl_token="tok-perf-l1")
    db.add(listener)
    await db.flush()

    target = Target(
        project_id=project.id,
        name="Listener A",
        listener_id=listener.id,
        dl_token="tok-perf-t1",
    )
    db.add(target)
    await db.flush()

    db.add(
        ListenerPtEntry(
            listener_id=listener.id,
            owner_id=owner.id,
            occurred_at=datetime.now(timezone.utc),
            pt=50000,
            memo="initial balance",
        )
    )

    f1 = File(
        owner_id=owner.id,
        uploaded_by=owner.id,
        filename="win1.png",
        original_name="win1.png",
        file_path="/tmp/win1.png",
        file_size=128,
        mime_type="image/png",
        stock_quantity=None,
    )
    db.add(f1)
    await db.flush()

    tag = PrizeTag(project_id=project.id, name="SSR", color="#ff0000")
    db.add(tag)
    await db.flush()

    # Standard gacha set (Scenarios A & B)
    gs_std = GachaSet(
        project_id=project.id,
        name="Standard Set",
        status=GachaSetStatus.ACTIVE.value,
        pt_per_roll=100,
    )
    db.add(gs_std)
    await db.flush()
    db.add(
        GachaPrize(
            gacha_set_id=gs_std.id,
            file_id=f1.id,
            tag_id=tag.id,
            name="Win Prize",
            weight=10,
            is_lose=False,
            point_value=2,
        )
    )

    # Pity gacha set: total_pt (500pt -> 1 choice) + every_n (5 -> 2 choices on 10-roll) = 3 choice grants
    gs_pity = GachaSet(
        project_id=project.id,
        name="Pity Set",
        status=GachaSetStatus.ACTIVE.value,
        pt_per_roll=100,
        pity_enabled=True,
        pity_rules=[
            {"type": "total_pt", "n": 500, "reward": "choice"},
            {"type": "every_n", "n": 5, "reward": "choice"},
        ],
    )
    db.add(gs_pity)
    await db.flush()
    db.add(
        GachaPrize(
            gacha_set_id=gs_pity.id,
            file_id=f1.id,
            tag_id=tag.id,
            name="Pity Win Prize",
            weight=10,
            is_lose=False,
            point_value=2,
        )
    )

    await db.commit()
    return project, target, f1, gs_std, gs_pity


@pytest.mark.asyncio
async def test_roll_sql_and_commit_counts_regression(
    client: AsyncClient,
    db_session: AsyncSession,
    test_user: User,
    test_user_token: str,
):
    """Ensure SQL statements, commits, UNION ALL scans, and tally reads stay within thresholds."""
    project, target, f1, gs_std, gs_pity = await _seed_roll_benchmark_fixture(db_session, test_user)
    headers = {"Authorization": f"Bearer {test_user_token}"}

    stmts, commits, detach = _attach_sql_counter(db_session)
    try:
        # Scenario A: Standard 10-roll (use_balance=False)
        stmts.clear()
        commits.clear()
        res_a = await client.post(
            f"/api/projects/{project.id}/gacha-sets/{gs_std.id}/roll",
            json={"target_id": target.id, "count": 10, "use_balance": False},
            headers=headers,
        )
        assert res_a.status_code == 200
        body_a = res_a.json()
        assert body_a["total_rolls"] == 10
        assert "draw_created_at" not in body_a
        assert len(stmts) <= 10, f"Scenario A exceeded 10 statements ({len(stmts)}): {stmts}"
        assert len(commits) == 1, f"Scenario A expected 1 commit, got {len(commits)}"
        assert sum(1 for s in stmts if "UNION ALL" in s) == 1
        assert sum(1 for s in stmts if "gacha_target_tallies" in s) == 1
        assert not any("UPDATE gacha_draws" in s for s in stmts)

        # Scenario B: Balance-enabled 10-roll (use_balance=True)
        stmts.clear()
        commits.clear()
        res_b = await client.post(
            f"/api/projects/{project.id}/gacha-sets/{gs_std.id}/roll",
            json={"target_id": target.id, "count": 10, "use_balance": True},
            headers=headers,
        )
        assert res_b.status_code == 200
        body_b = res_b.json()
        assert body_b["total_rolls"] == 10
        assert body_b["balance_used"] == 1000
        assert body_b["balance_short"] == 0
        assert len(stmts) <= 12, f"Scenario B exceeded 12 statements ({len(stmts)}): {stmts}"
        assert len(commits) == 1, f"Scenario B expected 1 commit, got {len(commits)}"
        assert sum(1 for s in stmts if "UNION ALL" in s) == 1
        assert sum(1 for s in stmts if "gacha_target_tallies" in s) == 1
        assert not any("UPDATE gacha_draws" in s for s in stmts)

        # Scenario C: total_pt pity + 3 choice grants + balance
        stmts.clear()
        commits.clear()
        res_c = await client.post(
            f"/api/projects/{project.id}/gacha-sets/{gs_pity.id}/roll",
            json={"target_id": target.id, "count": 10, "use_balance": True},
            headers=headers,
        )
        assert res_c.status_code == 200
        body_c = res_c.json()
        assert body_c["total_rolls"] == 10
        assert body_c["balance_used"] == 1000
        assert body_c["pity_choice_new"] == 3
        assert body_c["pity_pending"] == 3
        assert len(stmts) <= 13, f"Scenario C exceeded 13 statements ({len(stmts)}): {stmts}"
        assert len(commits) == 1, f"Scenario C expected 1 commit, got {len(commits)}"
        assert sum(1 for s in stmts if "UNION ALL" in s) == 1
        assert sum(1 for s in stmts if "gacha_target_tallies" in s) == 1
        assert not any("UPDATE gacha_draws" in s for s in stmts)
        assert not any("UPDATE gacha_pity_grants" in s for s in stmts)
    finally:
        detach()

    # Verify all 3 choice grants were linked to the draw in the single batch insert
    grants = (
        await db_session.scalars(
            select(GachaPityGrant).where(
                GachaPityGrant.gacha_set_id == gs_pity.id,
                GachaPityGrant.target_id == target.id,
            )
        )
    ).all()
    assert len(grants) == 3
    assert all(g.status == "pending" and g.draw_id == body_c["draw_id"] for g in grants)

    # Verify Distribution contains the won file
    dist = await db_session.scalar(
        select(Distribution).where(
            Distribution.project_id == project.id,
            Distribution.target_id == target.id,
        )
    )
    assert dist is not None
    assert set(dist.file_ids) == {f1.id}


@pytest.mark.asyncio
async def test_target_roll_snapshot_parity_with_mixed_legacy_compact_and_tally(
    db_session: AsyncSession,
    test_user: User,
):
    """Snapshot helper must match individual roll_store/gacha_engine queries across mixed records."""
    project = Project(name="Parity Event", created_by=test_user.id)
    db_session.add(project)
    await db_session.flush()

    target = Target(project_id=project.id, name="Member 1", dl_token="tok-parity-1")
    db_session.add(target)
    await db_session.flush()

    f_legacy = File(
        owner_id=test_user.id, uploaded_by=test_user.id,
        filename="leg.png", original_name="leg.png", file_path="/tmp/leg.png",
        file_size=10, mime_type="image/png",
    )
    f_compact = File(
        owner_id=test_user.id, uploaded_by=test_user.id,
        filename="cmp.png", original_name="cmp.png", file_path="/tmp/cmp.png",
        file_size=10, mime_type="image/png",
    )
    f_tally = File(
        owner_id=test_user.id, uploaded_by=test_user.id,
        filename="tly.png", original_name="tly.png", file_path="/tmp/tly.png",
        file_size=10, mime_type="image/png",
    )
    db_session.add_all([f_legacy, f_compact, f_tally])
    await db_session.flush()

    gs = GachaSet(
        project_id=project.id,
        name="Mixed Set",
        status=GachaSetStatus.ACTIVE.value,
        draw_mode=DrawMode.REPEATABLE.value,
        pt_per_roll=100,
        pity_counts_free=False,
    )
    db_session.add(gs)
    await db_session.flush()

    p_leg = GachaPrize(gacha_set_id=gs.id, file_id=f_legacy.id, name="LegacyWin", weight=10, is_lose=False, point_value=3)
    p_cmp = GachaPrize(gacha_set_id=gs.id, file_id=f_compact.id, name="CompactWin", weight=10, is_lose=False, point_value=5)
    p_nofile = GachaPrize(gacha_set_id=gs.id, file_id=None, name="NoFileWin", weight=10, is_lose=False, point_value=7)
    p_tally = GachaPrize(gacha_set_id=gs.id, file_id=f_tally.id, name="TallyWin", weight=10, is_lose=False, point_value=11)
    p_lose = GachaPrize(gacha_set_id=gs.id, file_id=None, name="Lose", weight=10, is_lose=True, point_value=1)
    db_session.add_all([p_leg, p_cmp, p_nofile, p_tally, p_lose])
    await db_session.flush()

    now = datetime.now(timezone.utc)

    # 1. Legacy GachaRoll rows: paid win, free lose, pity win, comp win, voided legacy row
    db_session.add_all([
        GachaRoll(gacha_set_id=gs.id, target_id=target.id, gacha_prize_id=p_leg.id, roll_number=1, is_pity=False, is_free_draw=False, is_comp=False, pt_spent=100, rolled_at=now),
        GachaRoll(gacha_set_id=gs.id, target_id=target.id, gacha_prize_id=p_lose.id, roll_number=2, is_pity=False, is_free_draw=True, is_comp=False, pt_spent=0, rolled_at=now),
        GachaRoll(gacha_set_id=gs.id, target_id=target.id, gacha_prize_id=p_nofile.id, roll_number=3, is_pity=True, is_free_draw=False, is_comp=False, pt_spent=0, rolled_at=now),
        GachaRoll(gacha_set_id=gs.id, target_id=target.id, gacha_prize_id=p_leg.id, roll_number=4, is_pity=False, is_free_draw=False, is_comp=True, pt_spent=500, rolled_at=now),
        # Voided legacy roll (must be excluded)
        GachaRoll(gacha_set_id=gs.id, target_id=target.id, gacha_prize_id=p_cmp.id, roll_number=5, is_pity=False, is_free_draw=False, is_comp=False, pt_spent=999, rolled_at=now, voided_at=now),
    ])

    # 2. Compact GachaDraw + GachaDrawItem rows: normal + swap + free + comp + voided draw
    d_norm = GachaDraw(gacha_set_id=gs.id, target_id=target.id, kind="count", created_at=now, seq={"v": 1, "p": [p_cmp.id], "i": [0]}, first_roll=5, roll_count=4, pt_total=250)
    d_comp = GachaDraw(gacha_set_id=gs.id, target_id=target.id, kind="comp", created_at=now, seq={"v": 1, "p": [p_cmp.id], "i": [0]}, first_roll=9, roll_count=1, pt_total=300)
    d_void = GachaDraw(gacha_set_id=gs.id, target_id=target.id, kind="count", created_at=now, voided_at=now, seq={"v": 1, "p": [p_cmp.id], "i": [0]}, first_roll=10, roll_count=5, pt_total=777)
    db_session.add_all([d_norm, d_comp, d_void])
    await db_session.flush()

    db_session.add_all([
        GachaDrawItem(draw_id=d_norm.id, gacha_set_id=gs.id, target_id=target.id, gacha_prize_id=p_cmp.id, is_pity=False, is_free_draw=False, is_comp=False, is_swap=False, count=2, pt_spent=200, created_at=now),
        # Swapped pity row (counts as paid!)
        GachaDrawItem(draw_id=d_norm.id, gacha_set_id=gs.id, target_id=target.id, gacha_prize_id=p_cmp.id, is_pity=True, is_free_draw=False, is_comp=False, is_swap=True, count=1, pt_spent=50, created_at=now),
        # Free draw row (counts as paid only when pity_counts_free=True)
        GachaDrawItem(draw_id=d_norm.id, gacha_set_id=gs.id, target_id=target.id, gacha_prize_id=p_lose.id, is_pity=False, is_free_draw=True, is_comp=False, is_swap=False, count=1, pt_spent=0, created_at=now),
        # Comp draw item (excluded from in_cum and paid, included in pt_spent)
        GachaDrawItem(draw_id=d_comp.id, gacha_set_id=gs.id, target_id=target.id, gacha_prize_id=p_cmp.id, is_pity=False, is_free_draw=False, is_comp=True, is_swap=False, count=1, pt_spent=300, created_at=now),
        # Voided draw item (excluded from everything)
        GachaDrawItem(draw_id=d_void.id, gacha_set_id=gs.id, target_id=target.id, gacha_prize_id=p_cmp.id, is_pity=False, is_free_draw=False, is_comp=False, is_swap=False, count=5, pt_spent=777, created_at=now),
    ])

    # 3. GachaTargetTally row
    db_session.add(
        GachaTargetTally(
            gacha_set_id=gs.id,
            target_id=target.id,
            paid_rolls=4,
            pt_spent=400,
            haipos_used=True,
            prizes={str(p_tally.id): 1, str(p_lose.id): 2},
        )
    )
    await db_session.commit()

    # Check parity for both pity_counts_free=False and pity_counts_free=True
    for counts_free in (False, True):
        gs.pity_counts_free = counts_free
        await db_session.commit()

        mine = (lambda L: L.c.gacha_set_id == gs.id, lambda L: L.c.target_id == target.id)
        exp_current_count = await roll_store.count_rolls(db_session, *mine, cum_only=True)
        exp_paid_before = await roll_store.count_paid(db_session, gs.id, target.id)
        exp_owned_prizes, exp_owned_files = await gacha_engine._get_target_owned_pity_identifiers(db_session, gs.id, target.id)
        exp_drawn_prizes = await gacha_engine.get_target_won_prize_ids(db_session, gs.id, target.id)
        L = roll_store.lines()
        exp_points = int(
            await db_session.scalar(
                select(
                    roll_store.func.coalesce(roll_store.func.sum(GachaPrize.point_value * L.c.n), 0)
                )
                .join(L, L.c.gacha_prize_id == GachaPrize.id)
                .where(
                    L.c.gacha_set_id == gs.id,
                    L.c.target_id == target.id,
                    L.c.is_pity == False,  # noqa: E712
                    L.c.is_free_draw == False,  # noqa: E712
                )
            )
            or 0
        )
        exp_tally = await roll_store.tally(db_session, gs.id, target.id)
        exp_cum_pt = await roll_store.sum_pt(db_session, *mine) + exp_tally.pt_spent

        loaded_gs = await gacha_engine.get_gacha_set_by_id(db_session, gs.id, include_roll_stats=False)
        for prizes_arg in (loaded_gs.prizes, None):
            snap = await roll_store.target_roll_snapshot(
                db_session,
                gs.id,
                target.id,
                pity_counts_free=counts_free,
                prizes=prizes_arg,
            )
            assert snap.current_count == exp_current_count
            assert snap.paid_before == exp_paid_before
            assert snap.already_owned_prize_ids == exp_owned_prizes
            assert snap.already_owned_file_ids == exp_owned_files
            assert snap.drawn_prize_ids == exp_drawn_prizes
            assert snap.current_points == exp_points
            assert snap.cum_pt_before == exp_cum_pt
            assert snap.haipos_used == exp_tally.haipos_used


@pytest.mark.asyncio
async def test_roll_end_to_end_mixed_records_parity(
    client: AsyncClient,
    db_session: AsyncSession,
    test_user: User,
    test_user_token: str,
):
    """End-to-end roll with mixed legacy, compact, and tally records produces exact roll/pity/is_new/distribution state."""
    project = Project(name="E2E Mixed", created_by=test_user.id)
    db_session.add(project)
    await db_session.flush()

    listener = Listener(owner_id=test_user.id, name="MixedUser", name_key="mixeduser", dl_token="tok-e2e-l")
    db_session.add(listener)
    await db_session.flush()

    target = Target(project_id=project.id, name="MixedUser", listener_id=listener.id, dl_token="tok-e2e-t")
    db_session.add(target)
    await db_session.flush()

    db_session.add(
        ListenerPtEntry(
            listener_id=listener.id,
            owner_id=test_user.id,
            occurred_at=datetime.now(timezone.utc),
            pt=5000,
            memo="seed",
        )
    )

    f_owned = File(
        owner_id=test_user.id, uploaded_by=test_user.id,
        filename="owned.png", original_name="owned.png", file_path="/tmp/owned.png",
        file_size=10, mime_type="image/png",
    )
    f_unowned = File(
        owner_id=test_user.id, uploaded_by=test_user.id,
        filename="unowned.png", original_name="unowned.png", file_path="/tmp/unowned.png",
        file_size=10, mime_type="image/png",
    )
    db_session.add_all([f_owned, f_unowned])
    await db_session.flush()

    gs = GachaSet(
        project_id=project.id,
        name="Mixed Pity Set",
        status=GachaSetStatus.ACTIVE.value,
        pt_per_roll=100,
        pity_enabled=True,
        pity_count=5,
        pity_rules=[{"type": "total_pt", "n": 500, "reward": "choice"}],
    )
    db_session.add(gs)
    await db_session.flush()

    # p_owned is always drawn (weight 100); p_unowned has weight 0 (only granted via pity)
    p_owned = GachaPrize(gacha_set_id=gs.id, file_id=f_owned.id, name="Owned", weight=100, is_lose=False, point_value=4)
    p_unowned = GachaPrize(gacha_set_id=gs.id, file_id=f_unowned.id, name="UnownedPity", weight=0, is_lose=False, point_value=0)
    db_session.add_all([p_owned, p_unowned])
    await db_session.flush()

    now = datetime.now(timezone.utc)
    # 1 legacy roll (paid=1, points=4, pt=100) + 1 compact roll (paid=1, points=4, pt=100) + tally (paid=2, pt=200)
    # Total before this roll: current_count=2, paid_before=4, current_points=8, cum_pt_before=400, owned={f_owned}
    db_session.add(
        GachaRoll(gacha_set_id=gs.id, target_id=target.id, gacha_prize_id=p_owned.id, roll_number=1, is_pity=False, is_free_draw=False, is_comp=False, pt_spent=100, rolled_at=now)
    )
    await roll_store.write_draw(
        db_session,
        gacha_set_id=gs.id,
        target_id=target.id,
        kind="count",
        rolls=[dict(gacha_prize_id=p_owned.id, roll_number=2, is_pity=False, is_free_draw=False, is_comp=False, pt_spent=100)],
    )
    db_session.add(
        GachaTargetTally(gacha_set_id=gs.id, target_id=target.id, paid_rolls=2, pt_spent=200, haipos_used=False, prizes={str(p_owned.id): 2})
    )
    await db_session.commit()

    headers = {"Authorization": f"Bearer {test_user_token}"}
    res = await client.post(
        f"/api/projects/{project.id}/gacha-sets/{gs.id}/roll?detail=rolls",
        json={"target_id": target.id, "count": 1, "use_balance": True},
        headers=headers,
    )
    assert res.status_code == 200
    body = res.json()

    # 1 paid roll brings paid_before 4 -> 5 (triggers pity_count=5) and cum_pt 400 -> 500 (triggers total_pt choice)
    assert body["is_pity"] is True
    assert body["pity_pending"] == 1
    assert body["balance_used"] == 100
    assert body["summary"]["point_total"] == 12  # 8 existing + 4 from this roll
    assert body["results"][0]["roll_number"] == 3
    assert body["results"][0]["prize_id"] == p_owned.id
    assert body["results"][0]["is_new"] is False
    assert body["results"][1]["roll_number"] == 4
    assert body["results"][1]["prize_id"] == p_unowned.id
    assert body["results"][1]["is_pity"] is True
    assert body["results"][1]["is_new"] is True

    dist = await db_session.scalar(
        select(Distribution).where(Distribution.project_id == project.id, Distribution.target_id == target.id)
    )
    assert dist is not None
    assert set(dist.file_ids) == {f_owned.id, f_unowned.id}


@pytest.mark.asyncio
async def test_touch_project_used_skips_update_when_recent(
    db_session: AsyncSession,
    test_user: User,
):
    """touch_project_used skips UPDATE projects when loaded Project.last_used_at is within 1 minute."""
    project = Project(
        name="Touch Test",
        created_by=test_user.id,
        last_used_at=datetime.now(timezone.utc),
    )
    db_session.add(project)
    await db_session.commit()

    stmts, commits, detach = _attach_sql_counter(db_session)
    try:
        # Recent last_used_at: 0 SQL statements, 0 commits
        await touch_project_used(db_session, project.id, project=project, commit=False)
        assert len(stmts) == 0
        assert len(commits) == 0

        # Stale last_used_at: 1 UPDATE statement, 1 commit when default commit=True
        project.last_used_at = datetime.now(timezone.utc) - timedelta(minutes=5)
        await db_session.commit()
        stmts.clear()
        commits.clear()

        await touch_project_used(db_session, project.id, project=project)
        assert any("UPDATE projects" in s for s in stmts)
        assert len(commits) == 1
    finally:
        detach()
