"""視聴者の「自分の景品」: 一覧（#93）と外す（#94）。"""


async def _add(client, token, dl_token):
    r = await client.post("/api/me/receive-links", json={"link": f"https://x/dl/{dl_token}"}, headers={"Authorization": f"Bearer {token}"})
    assert r.status_code in (200, 201), r.text
    return r.json()


async def test_list_then_rotated(client, test_user_token, test_other_user_token, test_project, test_target, test_target2):
    viewer = {"Authorization": f"Bearer {test_other_user_token}"}
    a = await _add(client, test_other_user_token, test_target.dl_token)
    b = await _add(client, test_other_user_token, test_target2.dl_token)
    rows = (await client.get("/api/me/receive-links", headers=viewer)).json()
    assert [r["id"] for r in rows] == [b["id"], a["id"]]
    assert all(r["status"] == "ok" and r["dl_url"] and r["file_count"] == 0 for r in rows)
    owner = {"Authorization": f"Bearer {test_user_token}"}
    assert (await client.post(f"/api/projects/{test_project.id}/targets/{test_target.id}/rotate-token", headers=owner)).status_code == 200
    rows = {r["id"]: r for r in (await client.get("/api/me/receive-links", headers=viewer)).json()}
    assert (rows[a["id"]]["status"], rows[a["id"]]["dl_url"], rows[a["id"]]["file_count"]) == ("rotated", None, None)
    assert rows[b["id"]]["status"] == "ok"
    # 他人には出ない
    assert (await client.get("/api/me/receive-links", headers=owner)).json() == []


async def test_delete_own_only(client, test_user_token, test_other_user_token, test_target):
    a = await _add(client, test_other_user_token, test_target.dl_token)
    before = (await client.get(f"/api/dl/{test_target.dl_token}")).json()
    owner = {"Authorization": f"Bearer {test_user_token}"}
    assert (await client.delete(f"/api/me/receive-links/{a['id']}", headers=owner)).status_code == 404
    viewer = {"Authorization": f"Bearer {test_other_user_token}"}
    assert len((await client.get("/api/me/receive-links", headers=viewer)).json()) == 1
    r = await client.delete(f"/api/me/receive-links/{a['id']}", headers=viewer)
    assert r.status_code == 204 and r.content == b""
    assert (await client.get("/api/me/receive-links", headers=viewer)).json() == []
    assert (await client.get(f"/api/dl/{test_target.dl_token}")).json() == before


async def test_list_file_count_parity_with_dl_page(
    client,
    db_session,
    test_user,
    test_other_user_token,
    test_project,
):
    """list_receive_links の file_count が get_target_dl_page_data の 5 リスト合計と一致する。"""
    from datetime import datetime, timedelta, timezone
    from app.models.file import File
    from app.models.gacha import (
        GachaDraw,
        GachaDrawItem,
        GachaPrize,
        GachaRoll,
        GachaSet,
        PrizeFileOverride,
    )
    from app.models.prize_tag import PrizeTag
    from app.models.target import Target
    from app.services.target import get_target_dl_page_data

    now = datetime.now(timezone.utc)
    f_img = File(
        owner_id=test_user.id, project_id=test_project.id, filename="a.png",
        original_name="a.png", file_path="/tmp/a.png", file_size=10,
        mime_type="image/png", uploaded_by=test_user.id, file_type="file",
    )
    f_txt = File(
        owner_id=test_user.id, project_id=test_project.id, filename="text_entry",
        original_name="note", file_path="", file_size=0, mime_type="text/plain",
        uploaded_by=test_user.id, file_type="text", text_content="hello",
    )
    f_override = File(
        owner_id=test_user.id, project_id=test_project.id, filename="ov.png",
        original_name="ov.png", file_path="/tmp/ov.png", file_size=20,
        mime_type="image/png", uploaded_by=test_user.id, file_type="file",
    )
    f_voided = File(
        owner_id=test_user.id, project_id=test_project.id, filename="void.png",
        original_name="void.png", file_path="/tmp/void.png", file_size=30,
        mime_type="image/png", uploaded_by=test_user.id, file_type="file",
    )
    db_session.add_all([f_img, f_txt, f_override, f_voided])
    await db_session.flush()

    gset1 = GachaSet(project_id=test_project.id, name="Set 1")
    gset2 = GachaSet(project_id=test_project.id, name="Set 2")
    db_session.add_all([gset1, gset2])
    await db_session.flush()

    tag_r = PrizeTag(project_id=test_project.id, gacha_set_id=gset1.id, name="R")
    tag_sr = PrizeTag(project_id=test_project.id, gacha_set_id=gset1.id, name="SR")
    db_session.add_all([tag_r, tag_sr])
    await db_session.flush()

    # Set 1 prizes
    p_s1_r_img_a = GachaPrize(gacha_set_id=gset1.id, file_id=f_img.id, tag_id=tag_r.id, name="P1")
    p_s1_r_img_b = GachaPrize(gacha_set_id=gset1.id, file_id=f_img.id, tag_id=tag_r.id, name="P1-dup")
    p_s1_sr_img = GachaPrize(gacha_set_id=gset1.id, file_id=f_img.id, tag_id=tag_sr.id, name="P2-diff-tag")
    p_s1_override = GachaPrize(gacha_set_id=gset1.id, file_id=f_img.id, tag_id=tag_r.id, name="P3-override")
    p_s1_txt = GachaPrize(gacha_set_id=gset1.id, file_id=f_txt.id, tag_id=None, name="P4-text")
    p_s1_placeholder = GachaPrize(gacha_set_id=gset1.id, file_id=None, tag_id=None, name="P5-pending", is_placeholder=True)
    p_s1_fileless = GachaPrize(gacha_set_id=gset1.id, file_id=None, tag_id=None, name="P6-fileless", is_placeholder=False)
    p_s1_lose = GachaPrize(gacha_set_id=gset1.id, file_id=None, tag_id=None, name="P7-lose", is_lose=True)
    p_s1_voided = GachaPrize(gacha_set_id=gset1.id, file_id=f_voided.id, tag_id=None, name="P8-voided")
    # Set 2 prize sharing f_img
    p_s2_img = GachaPrize(gacha_set_id=gset2.id, file_id=f_img.id, tag_id=None, name="S2-P1")
    db_session.add_all([
        p_s1_r_img_a, p_s1_r_img_b, p_s1_sr_img, p_s1_override, p_s1_txt,
        p_s1_placeholder, p_s1_fileless, p_s1_lose, p_s1_voided, p_s2_img,
    ])
    await db_session.flush()

    t_mixed = Target(
        project_id=test_project.id,
        name="MixedTarget",
        dl_token=Target.generate_dl_token(),
        common_files=[f_img.id, f_img.id, f_txt.id, 999999],
    )
    t_override_only = Target(
        project_id=test_project.id,
        name="OverrideOnlyTarget",
        dl_token=Target.generate_dl_token(),
        common_files=[],
    )
    t_rotated = Target(
        project_id=test_project.id,
        name="RotatedTarget",
        dl_token=Target.generate_dl_token(),
    )
    t_archived = Target(
        project_id=test_project.id,
        name="ArchivedTarget",
        dl_token=Target.generate_dl_token(),
    )
    t_expired = Target(
        project_id=test_project.id,
        name="ExpiredTarget",
        dl_token=Target.generate_dl_token(),
    )
    db_session.add_all([t_mixed, t_override_only, t_rotated, t_archived, t_expired])
    await db_session.flush()

    # Legacy rolls on t_mixed (including duplicate same key, different tag, different set, lose, voided)
    db_session.add_all([
        GachaRoll(gacha_set_id=gset1.id, target_id=t_mixed.id, gacha_prize_id=p_s1_r_img_a.id, roll_number=1),
        GachaRoll(gacha_set_id=gset1.id, target_id=t_mixed.id, gacha_prize_id=p_s1_r_img_b.id, roll_number=2),
        GachaRoll(gacha_set_id=gset1.id, target_id=t_mixed.id, gacha_prize_id=p_s1_sr_img.id, roll_number=3),
        GachaRoll(gacha_set_id=gset1.id, target_id=t_mixed.id, gacha_prize_id=p_s1_override.id, roll_number=4),
        GachaRoll(gacha_set_id=gset1.id, target_id=t_mixed.id, gacha_prize_id=p_s1_lose.id, roll_number=5),
        GachaRoll(gacha_set_id=gset1.id, target_id=t_mixed.id, gacha_prize_id=p_s1_voided.id, roll_number=6, voided_at=now),
        GachaRoll(gacha_set_id=gset2.id, target_id=t_mixed.id, gacha_prize_id=p_s2_img.id, roll_number=1),
    ])
    # Compact draw on t_mixed (text file, placeholder, file-less)
    draw_ok = GachaDraw(gacha_set_id=gset1.id, target_id=t_mixed.id, seq={"v": 1, "p": [], "i": []})
    draw_voided = GachaDraw(gacha_set_id=gset1.id, target_id=t_mixed.id, voided_at=now, seq={"v": 1, "p": [], "i": []})
    draw_ov = GachaDraw(gacha_set_id=gset1.id, target_id=t_override_only.id, seq={"v": 1, "p": [], "i": []})
    db_session.add_all([draw_ok, draw_voided, draw_ov])
    await db_session.flush()

    db_session.add_all([
        GachaDrawItem(draw_id=draw_ok.id, gacha_set_id=gset1.id, target_id=t_mixed.id, gacha_prize_id=p_s1_txt.id, count=2, created_at=now),
        GachaDrawItem(draw_id=draw_ok.id, gacha_set_id=gset1.id, target_id=t_mixed.id, gacha_prize_id=p_s1_placeholder.id, count=1, created_at=now),
        GachaDrawItem(draw_id=draw_ok.id, gacha_set_id=gset1.id, target_id=t_mixed.id, gacha_prize_id=p_s1_fileless.id, count=1, created_at=now),
        GachaDrawItem(draw_id=draw_voided.id, gacha_set_id=gset1.id, target_id=t_mixed.id, gacha_prize_id=p_s1_voided.id, count=1, created_at=now),
        # Override a placeholder prize on t_override_only
        GachaDrawItem(draw_id=draw_ov.id, gacha_set_id=gset1.id, target_id=t_override_only.id, gacha_prize_id=p_s1_placeholder.id, count=1, created_at=now),
    ])
    db_session.add_all([
        PrizeFileOverride(gacha_prize_id=p_s1_override.id, target_id=t_mixed.id, file_id=f_override.id),
        PrizeFileOverride(gacha_prize_id=p_s1_placeholder.id, target_id=t_override_only.id, file_id=f_override.id),
    ])
    await db_session.commit()

    # Register all links while active
    link_ids = {}
    for t in [t_mixed, t_override_only, t_rotated, t_archived, t_expired]:
        rec = await _add(client, test_other_user_token, t.dl_token)
        link_ids[t.name] = rec["id"]

    # Transition rotated / archived / expired targets
    t_rotated.rotate_dl_token()
    t_archived.is_archived = True
    t_archived.archived_name = "ArchivedTarget (2026)"
    t_expired.expires_at = now - timedelta(hours=1)
    await db_session.commit()

    viewer = {"Authorization": f"Bearer {test_other_user_token}"}
    rows = (await client.get("/api/me/receive-links", headers=viewer)).json()
    by_id = {r["id"]: r for r in rows}

    for active_target in [t_mixed, t_override_only]:
        page = await get_target_dl_page_data(db_session, active_target.dl_token)
        expected = (
            len(page["files"])
            + len(page["text_entries"])
            + len(page.get("pending_entries", []))
            + len(page["common_files"])
            + len(page["common_text_entries"])
        )
        row = by_id[link_ids[active_target.name]]
        assert row["status"] == "ok"
        assert row["dl_url"] == f"/dl/{active_target.dl_token}"
        assert row["file_count"] == expected

    # Sanity-check exact expected counts (t_mixed: 7 won + 2 common = 9; t_override_only: 1)
    assert by_id[link_ids["MixedTarget"]]["file_count"] == 9
    assert by_id[link_ids["OverrideOnlyTarget"]]["file_count"] == 1

    # Inactive targets return None for file_count and dl_url
    assert by_id[link_ids["RotatedTarget"]]["status"] == "rotated"
    assert by_id[link_ids["RotatedTarget"]]["file_count"] is None
    assert by_id[link_ids["RotatedTarget"]]["dl_url"] is None

    assert by_id[link_ids["ArchivedTarget"]]["status"] == "archived"
    assert by_id[link_ids["ArchivedTarget"]]["file_count"] is None
    assert by_id[link_ids["ArchivedTarget"]]["dl_url"] is None
    assert by_id[link_ids["ArchivedTarget"]]["target_name"] == "ArchivedTarget (2026)"

    assert by_id[link_ids["ExpiredTarget"]]["status"] == "archived"
    assert by_id[link_ids["ExpiredTarget"]]["file_count"] is None
    assert by_id[link_ids["ExpiredTarget"]]["dl_url"] is None


async def test_list_query_count_is_constant(
    client,
    db_session,
    test_engine,
    test_user,
    test_other_user_token,
    test_project,
    monkeypatch,
):
    """GET /api/me/receive-links の SQL クエリ数がリンク件数によらず定数（最大 4 本）であること。"""
    from sqlalchemy import event
    from app.models.file import File
    from app.models.gacha import GachaPrize, GachaRoll, GachaSet
    from app.models.target import Target
    from app.services import roll_store, target as target_service

    def _forbid(*args, **kwargs):
        raise AssertionError("list_receive_links must not call get_target_dl_page_data or roll_store.hydrate")

    monkeypatch.setattr(target_service, "get_target_dl_page_data", _forbid)
    monkeypatch.setattr(roll_store, "hydrate", _forbid)

    f1 = File(
        owner_id=test_user.id, project_id=test_project.id, filename="f1.png",
        original_name="f1.png", file_path="/tmp/f1.png", file_size=10,
        mime_type="image/png", uploaded_by=test_user.id, file_type="file",
    )
    f_common = File(
        owner_id=test_user.id, project_id=test_project.id, filename="c1.png",
        original_name="c1.png", file_path="/tmp/c1.png", file_size=10,
        mime_type="image/png", uploaded_by=test_user.id, file_type="file",
    )
    db_session.add_all([f1, f_common])
    await db_session.flush()

    gset = GachaSet(project_id=test_project.id, name="BenchSet")
    db_session.add(gset)
    await db_session.flush()

    prize = GachaPrize(gacha_set_id=gset.id, file_id=f1.id, name="Prize1")
    db_session.add(prize)
    await db_session.flush()

    viewer = {"Authorization": f"Bearer {test_other_user_token}"}
    created = 0

    for target_count in (1, 5, 10, 25):
        while created < target_count:
            created += 1
            t = Target(
                project_id=test_project.id,
                name=f"Viewer-{created}",
                dl_token=Target.generate_dl_token(),
                common_files=[f_common.id] if created % 2 == 0 else [],
            )
            db_session.add(t)
            await db_session.flush()
            db_session.add(
                GachaRoll(
                    gacha_set_id=gset.id,
                    target_id=t.id,
                    gacha_prize_id=prize.id,
                    roll_number=1,
                )
            )
            await db_session.commit()
            await _add(client, test_other_user_token, t.dl_token)

        queries = []

        def _count_query(conn, cursor, statement, parameters, context, executemany):
            queries.append(statement)

        event.listen(test_engine.sync_engine, "before_cursor_execute", _count_query)
        try:
            resp = await client.get("/api/me/receive-links", headers=viewer)
        finally:
            event.remove(test_engine.sync_engine, "before_cursor_execute", _count_query)

        assert resp.status_code == 200
        rows = resp.json()
        assert len(rows) == target_count
        # 1 link has no common_files -> <= 3 queries; >=2 links have common_files -> <= 4 queries
        expected_max = 3 if target_count == 1 else 4
        assert len(queries) <= expected_max, f"Expected <= {expected_max} SQL queries for {target_count} links, got {len(queries)}"

