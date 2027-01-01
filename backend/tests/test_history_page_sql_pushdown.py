"""Regression tests for SQL draw grouping/sorting pushdown in roll_store.page_new_first."""
from datetime import datetime, timedelta, timezone
import random

from sqlalchemy import event, select

from app.models.gacha import DrawMode, GachaDraw, GachaDrawItem, GachaPrize, GachaRoll, GachaSet, GachaSetStatus
from app.models.project import Project
from app.models.prize_tag import PrizeTag
from app.models.target import Target
from app.services import roll_store


async def _seed_mixed_history(db_session, user_id: int):
    """Seed a public project with interleaved legacy GachaRoll and compact GachaDraw records,
    including equal timestamps, multiple draws at the same timestamp, and lose/win prizes."""
    project = Project(name="MixedParity", created_by=user_id, is_public=True)
    db_session.add(project)
    await db_session.flush()

    gset = GachaSet(
        project_id=project.id,
        name="MixedSet",
        draw_mode=DrawMode.REPEATABLE.value,
        status=GachaSetStatus.ACTIVE.value,
    )
    db_session.add(gset)
    await db_session.flush()

    tag_ssr = PrizeTag(project_id=project.id, gacha_set_id=gset.id, name="SSR", color="#ff0000", sort_order=1)
    tag_n = PrizeTag(project_id=project.id, gacha_set_id=gset.id, name="N", color="#cccccc", sort_order=2)
    db_session.add_all([tag_ssr, tag_n])
    await db_session.flush()

    p_win = GachaPrize(gacha_set_id=gset.id, name="WinSSR", weight=1, tag_id=tag_ssr.id, is_lose=False)
    p_norm = GachaPrize(gacha_set_id=gset.id, name="NormN", weight=1, tag_id=tag_n.id, is_lose=False)
    p_lose = GachaPrize(gacha_set_id=gset.id, name="Lose", weight=1, is_lose=True)
    db_session.add_all([p_win, p_norm, p_lose])

    target = Target(project_id=project.id, name="Alice", dl_token="mixed-parity-token")
    db_session.add(target)
    await db_session.flush()

    t0 = datetime(2026, 6, 1, 12, 0, 0, tzinfo=timezone.utc)
    roll_num = 1

    # 1) Legacy rolls at t0 + 0s (with NULL timestamp row too)
    db_session.add(GachaRoll(
        gacha_set_id=gset.id, target_id=target.id, gacha_prize_id=p_win.id,
        roll_number=roll_num, pt_spent=100, rolled_at=None,
    ))
    roll_num += 1

    for sec, prize in [(0, p_win), (1, p_lose), (2, p_norm)]:
        db_session.add(GachaRoll(
            gacha_set_id=gset.id, target_id=target.id, gacha_prize_id=prize.id,
            roll_number=roll_num, pt_spent=100, rolled_at=t0 + timedelta(seconds=sec),
        ))
        roll_num += 1

    # 2) Compact draw at exact same timestamp as legacy roll (t0 + 2s) -> compact must come first
    await roll_store.write_draw(
        db_session,
        gacha_set_id=gset.id,
        target_id=target.id,
        rolls=[
            {"gacha_prize_id": p_lose.id, "roll_number": roll_num, "pt_spent": 100},
            {"gacha_prize_id": p_win.id, "roll_number": roll_num + 1, "is_pity": True, "pt_spent": 0},
            {"gacha_prize_id": p_norm.id, "roll_number": roll_num + 2, "pt_spent": 100},
        ],
        created_at=t0 + timedelta(seconds=2),
    )
    roll_num += 3

    # 3) Two compact draws at the exact same timestamp (t0 + 5s) -> higher draw_id comes first
    for _ in range(2):
        await roll_store.write_draw(
            db_session,
            gacha_set_id=gset.id,
            target_id=target.id,
            rolls=[
                {"gacha_prize_id": p_win.id, "roll_number": roll_num, "pt_spent": 100},
                {"gacha_prize_id": p_lose.id, "roll_number": roll_num + 1, "pt_spent": 100},
                {"gacha_prize_id": p_norm.id, "roll_number": roll_num + 2, "pt_spent": 100},
                {"gacha_prize_id": p_win.id, "roll_number": roll_num + 3, "pt_spent": 100},
            ],
            created_at=t0 + timedelta(seconds=5),
        )
        roll_num += 4

    # 4) Newer legacy roll at t0 + 6s
    db_session.add(GachaRoll(
        gacha_set_id=gset.id, target_id=target.id, gacha_prize_id=p_win.id,
        roll_number=roll_num, pt_spent=100, rolled_at=t0 + timedelta(seconds=6),
    ))
    roll_num += 1

    # 5) Newest compact draw at t0 + 7s
    await roll_store.write_draw(
        db_session,
        gacha_set_id=gset.id,
        target_id=target.id,
        rolls=[
            {"gacha_prize_id": p_lose.id, "roll_number": roll_num, "pt_spent": 100},
            {"gacha_prize_id": p_win.id, "roll_number": roll_num + 1, "pt_spent": 100},
            {"gacha_prize_id": p_lose.id, "roll_number": roll_num + 2, "pt_spent": 100},
            {"gacha_prize_id": p_norm.id, "roll_number": roll_num + 3, "pt_spent": 100},
        ],
        created_at=t0 + timedelta(seconds=7),
    )

    await db_session.commit()
    return project, gset, tag_ssr, p_win, p_norm, p_lose


async def test_mixed_legacy_and_compact_pagination_parity(client, db_session, test_user, test_user_token):
    """Admin and public history pages 1..N match full-history ordering across mixed legacy/compact draws,
    equal timestamps, NULL timestamps, and partial prize filters."""
    project, gset, tag_ssr, p_win, _, _ = await _seed_mixed_history(db_session, test_user.id)
    h = {"Authorization": f"Bearer {test_user_token}"}

    # Reference full list from rolls_for(order="new")
    all_ref = await roll_store.rolls_for(db_session, gacha_set_ids=[gset.id], order="new")
    expected_ids = [r.id for r in all_ref]

    # 1) Admin history across small pages (page_size=4)
    admin_collected = []
    page = 1
    while True:
        r = await client.get(f"/api/projects/{project.id}/gacha-history?page={page}&page_size=4", headers=h)
        assert r.status_code == 200, r.text
        body = r.json()
        assert body["total"] == len(expected_ids)
        if not body["items"]:
            break
        admin_collected.extend(body["items"])
        page += 1
    assert [it["id"] for it in admin_collected] == expected_ids

    # 2) Public history across small pages (page_size=4)
    client.cookies.clear()
    public_collected = []
    page = 1
    while True:
        r = await client.get(f"/api/public/projects/{project.id}/history?page={page}&page_size=4")
        assert r.status_code == 200, r.text
        body = r.json()
        assert body["total"] == len(expected_ids)
        if not body["items"]:
            break
        public_collected.extend(body["items"])
        page += 1
    assert [it["id"] for it in public_collected] == expected_ids

    # 3) Partial prize filter: exclude_lose=true across pages (page_size=3)
    nolose_all = (await client.get(f"/api/projects/{project.id}/gacha-history?exclude_lose=true&page_size=200", headers=h)).json()
    nolose_paged = []
    for p in range(1, 10):
        b = (await client.get(f"/api/projects/{project.id}/gacha-history?exclude_lose=true&page={p}&page_size=3", headers=h)).json()
        if not b["items"]:
            break
        nolose_paged.extend(b["items"])
    assert nolose_paged == nolose_all["items"]
    assert len(nolose_paged) == nolose_all["total"]

    # 4) Partial prize filter: tag_ids (SSR only) across pages (page_size=2)
    ssr_all = (await client.get(f"/api/projects/{project.id}/gacha-history?tag_ids={tag_ssr.id}&page_size=200", headers=h)).json()
    ssr_paged = []
    for p in range(1, 10):
        b = (await client.get(f"/api/projects/{project.id}/gacha-history?tag_ids={tag_ssr.id}&page={p}&page_size=2", headers=h)).json()
        if not b["items"]:
            break
        ssr_paged.extend(b["items"])
    assert ssr_paged == ssr_all["items"]
    assert [it["id"] for it in ssr_paged] == [r.id for r in all_ref if r.gacha_prize_id == p_win.id]


async def test_10000_roll_history_uses_sql_limit_and_skips_offpage_draws(test_engine, db_session, test_user, monkeypatch):
    """Verify page_new_first executes SQL GROUP BY + ORDER BY DESC NULLS LAST + LIMIT on compact draws,
    never loads off-page GachaDraw rows, and constructs at most `limit` RollView objects."""
    project = Project(name="LargeHistory", created_by=test_user.id, is_public=True)
    db_session.add(project)
    await db_session.flush()
    gset = GachaSet(
        project_id=project.id,
        name="LargeSet",
        draw_mode=DrawMode.REPEATABLE.value,
        status=GachaSetStatus.ACTIVE.value,
    )
    db_session.add(gset)
    await db_session.flush()
    prizes = [
        GachaPrize(gacha_set_id=gset.id, name=f"P{i}", weight=1, is_lose=(i == 3))
        for i in range(4)
    ]
    db_session.add_all(prizes)
    target = Target(project_id=project.id, name="Bob", dl_token="large-history-token")
    db_session.add(target)
    await db_session.flush()

    rng = random.Random(123)
    base_time = datetime(2026, 1, 1, tzinfo=timezone.utc)
    roll_num = 1
    for d_idx in range(1000):
        rolls = [
            {"gacha_prize_id": rng.choice(prizes).id, "roll_number": roll_num + k, "pt_spent": 100}
            for k in range(10)
        ]
        roll_num += 10
        await roll_store.write_draw(
            db_session,
            gacha_set_id=gset.id,
            target_id=target.id,
            rolls=rolls,
            created_at=base_time + timedelta(seconds=d_idx),
        )
    await db_session.commit()

    I = GachaDrawItem
    legacy_q = (
        select(GachaRoll.id, GachaRoll.rolled_at)
        .join(GachaSet, GachaRoll.gacha_set_id == GachaSet.id)
        .where(GachaSet.project_id == project.id, GachaRoll.voided_at.is_(None))
    )
    items_q = (
        select(I.draw_id, I.gacha_prize_id, I.is_pity, I.is_free_draw, I.is_comp, I.count, I.created_at)
        .join(GachaSet, I.gacha_set_id == GachaSet.id)
        .join(GachaDraw, GachaDraw.id == I.draw_id)
        .where(GachaSet.project_id == project.id, GachaDraw.voided_at.is_(None))
    )

    executed_sql = []

    def _on_before_execute(conn, cursor, statement, parameters, context, executemany):
        executed_sql.append(statement)

    orig_rv = roll_store.RollView
    rv_count = 0

    def _counting_rv(*args, **kwargs):
        nonlocal rv_count
        rv_count += 1
        return orig_rv(*args, **kwargs)

    orig_execute = db_session.execute
    row_counts = []

    async def _tracked_execute(stmt, *args, **kwargs):
        res = await orig_execute(stmt, *args, **kwargs)
        rows = res.all()
        sql_text = str(stmt.compile(dialect=test_engine.dialect))
        row_counts.append((sql_text, len(rows)))

        class _ScalarProxy:
            def all(self_inner):
                return [r[0] for r in rows]

        class _Proxy:
            def all(self_inner):
                return rows

            def scalars(self_inner):
                return _ScalarProxy()

        return _Proxy()

    event.listen(test_engine.sync_engine, "before_cursor_execute", _on_before_execute)
    monkeypatch.setattr(roll_store, "RollView", _counting_rv)
    monkeypatch.setattr(db_session, "execute", _tracked_execute)
    try:
        # Page 1: offset=0, limit=50
        p1 = await roll_store.page_new_first(db_session, legacy_q, items_q, offset=0, limit=50)
        assert len(p1) == 50
        assert [r.roll_number for r in p1] == list(range(10000, 9950, -1))
        assert rv_count == 50

        grouped_sql = [s for s in executed_sql if "GROUP BY" in s.upper() and "GACHA_DRAW_ITEMS" in s.upper()]
        assert len(grouped_sql) == 1
        assert "LIMIT" in grouped_sql[0].upper()
        assert "NULLS LAST" in grouped_sql[0].upper()

        grouped_rows = [n for sql, n in row_counts if "GROUP BY" in sql.upper()]
        assert grouped_rows == [50]
        draw_fetch_rows = [n for sql, n in row_counts if "FROM GACHA_DRAWS" in sql.upper() and "GROUP BY" not in sql.upper() and "GACHA_DRAW_ITEMS" not in sql.upper()]
        assert draw_fetch_rows == [5]  # Only 5 draws (5 * 10 = 50 rolls) loaded

        # Mid-history page: offset=500, limit=50
        executed_sql.clear()
        row_counts.clear()
        rv_count = 0
        p11 = await roll_store.page_new_first(db_session, legacy_q, items_q, offset=500, limit=50)
        assert len(p11) == 50
        assert [r.roll_number for r in p11] == list(range(9500, 9450, -1))
        assert rv_count == 50

        draw_fetch_rows = [n for sql, n in row_counts if "FROM GACHA_DRAWS" in sql.upper() and "GROUP BY" not in sql.upper() and "GACHA_DRAW_ITEMS" not in sql.upper()]
        assert draw_fetch_rows == [5]  # Only the 5 overlapping draws, NOT 55 draws from 0..550

        # Beyond-end offset: offset=20000, limit=50 -> no GachaDraw rows loaded
        executed_sql.clear()
        row_counts.clear()
        rv_count = 0
        empty = await roll_store.page_new_first(db_session, legacy_q, items_q, offset=20000, limit=50)
        assert empty == []
        assert rv_count == 0
        draw_fetch_rows = [n for sql, n in row_counts if "FROM GACHA_DRAWS" in sql.upper() and "GROUP BY" not in sql.upper() and "GACHA_DRAW_ITEMS" not in sql.upper()]
        assert draw_fetch_rows == []
    finally:
        event.remove(test_engine.sync_engine, "before_cursor_execute", _on_before_execute)


async def test_single_large_compact_draw_expands_only_requested_slice(db_session, test_user, monkeypatch):
    """A single GachaDraw with 2,000 rolls only constructs RollView objects for the requested page slice."""
    project = Project(name="SingleBigDraw", created_by=test_user.id, is_public=True)
    db_session.add(project)
    await db_session.flush()
    gset = GachaSet(
        project_id=project.id,
        name="BigDrawSet",
        draw_mode=DrawMode.REPEATABLE.value,
        status=GachaSetStatus.ACTIVE.value,
    )
    db_session.add(gset)
    await db_session.flush()
    p_win = GachaPrize(gacha_set_id=gset.id, name="Win", weight=1, is_lose=False)
    p_lose = GachaPrize(gacha_set_id=gset.id, name="Lose", weight=1, is_lose=True)
    db_session.add_all([p_win, p_lose])
    target = Target(project_id=project.id, name="Carol", dl_token="single-big-draw-token")
    db_session.add(target)
    await db_session.flush()

    # Alternate Win (odd roll_number) and Lose (even roll_number) across 2,000 rolls
    rolls = [
        {"gacha_prize_id": p_win.id if (k % 2 == 0) else p_lose.id, "roll_number": k + 1, "pt_spent": 100}
        for k in range(2000)
    ]
    await roll_store.write_draw(
        db_session,
        gacha_set_id=gset.id,
        target_id=target.id,
        rolls=rolls,
        created_at=datetime(2026, 6, 1, tzinfo=timezone.utc),
    )
    await db_session.commit()

    I = GachaDrawItem
    legacy_q = select(GachaRoll.id, GachaRoll.rolled_at).where(GachaRoll.gacha_set_id == gset.id)
    # Filtered to Win only (1,000 matching rolls: odd numbers 1, 3, ..., 1999)
    items_q = (
        select(I.draw_id, I.gacha_prize_id, I.is_pity, I.is_free_draw, I.is_comp, I.count, I.created_at)
        .join(GachaPrize, I.gacha_prize_id == GachaPrize.id)
        .where(I.gacha_set_id == gset.id, GachaPrize.is_lose == False)  # noqa: E712
    )

    orig_rv = roll_store.RollView
    rv_count = 0

    def _counting_rv(*args, **kwargs):
        nonlocal rv_count
        rv_count += 1
        return orig_rv(*args, **kwargs)

    monkeypatch.setattr(roll_store, "RollView", _counting_rv)

    # Page 1: newest 50 wins -> 1999, 1997, ..., 1901
    p1 = await roll_store.page_new_first(db_session, legacy_q, items_q, offset=0, limit=50)
    assert [r.roll_number for r in p1] == list(range(1999, 1899, -2))
    assert rv_count == 50

    # Mid-draw page: offset=200, limit=30 -> 1599, 1597, ..., 1541
    rv_count = 0
    pmid = await roll_store.page_new_first(db_session, legacy_q, items_q, offset=200, limit=30)
    assert [r.roll_number for r in pmid] == list(range(1599, 1539, -2))
    assert rv_count == 30

    # limit=0 edge case
    rv_count = 0
    assert await roll_store.page_new_first(db_session, legacy_q, items_q, offset=0, limit=0) == []
    assert rv_count == 0
