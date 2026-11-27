from datetime import datetime, timezone

from app.models.gacha import GachaPrize, GachaRoll, GachaSet, GachaSetStatus


async def _create_gacha_set(db_session, project_id, name, status=GachaSetStatus.ACTIVE.value):
    gacha_set = GachaSet(project_id=project_id, name=name, status=status)
    db_session.add(gacha_set)
    await db_session.flush()
    return gacha_set


async def _roll_gacha_set(db_session, gacha_set, target, prize, rolled_at):
    db_session.add(
        GachaRoll(
            gacha_set_id=gacha_set.id,
            target_id=target.id,
            gacha_prize_id=prize.id,
            roll_number=1,
            rolled_at=rolled_at,
        )
    )
    await db_session.flush()


async def test_gacha_sets_without_filters_keep_existing_results(
    client, db_session, test_project, test_other_project, test_user_token, auth_headers
):
    own_ids = []
    for name in ("keep-a", "keep-b", "keep-c"):
        gacha_set = await _create_gacha_set(db_session, test_project.id, name)
        own_ids.append(gacha_set.id)
    await _create_gacha_set(db_session, test_other_project.id, "other")

    response = await client.get(
        f"/api/projects/{test_project.id}/gacha-sets", headers=auth_headers(test_user_token)
    )

    assert response.status_code == 200
    body = response.json()
    assert body["total"] == 3
    assert [item["id"] for item in body["items"]] == own_ids


async def test_gacha_sets_filter_sort_and_paginate_matches_requested_page(
    client, db_session, test_project, test_other_project, test_user_token, auth_headers
):
    from app.models.target import Target

    target = Target(
        project_id=test_project.id,
        name="example-target",
        dl_token="example-token-gacha-target",
        short_code="gacha01",
    )
    db_session.add(target)
    recent = await _create_gacha_set(db_session, test_project.id, "Alpha recent")
    old = await _create_gacha_set(db_session, test_project.id, "Alpha old")
    prize = GachaPrize(gacha_set_id=recent.id, name="example-prize", weight=1, is_lose=True)
    db_session.add(prize)
    await db_session.flush()
    await _roll_gacha_set(db_session, recent, target, prize, datetime(2026, 1, 3, tzinfo=timezone.utc))
    await _roll_gacha_set(db_session, old, target, prize, datetime(2026, 1, 2, tzinfo=timezone.utc))
    await _create_gacha_set(db_session, test_project.id, "Alpha draft", GachaSetStatus.DRAFT.value)
    await _create_gacha_set(db_session, test_project.id, "Other name")
    await _create_gacha_set(db_session, test_other_project.id, "Alpha foreign")
    for number in range(53):
        await _create_gacha_set(db_session, test_project.id, f"Alpha filler-{number:02d}")

    params = {"q": "Alpha", "status": "active", "sort": "last_rolled", "page": 1, "page_size": 50}
    response = await client.get(
        f"/api/projects/{test_project.id}/gacha-sets", params=params, headers=auth_headers(test_user_token)
    )

    assert response.status_code == 200
    body = response.json()
    assert body["total"] == 55
    assert body["status_counts"]["active"] == 55
    assert len(body["items"]) == 50
    assert body["items"][0]["name"] == "Alpha recent"
    assert body["items"][1]["name"] == "Alpha old"
    assert body["items"][0]["roll_count"] == 1
    assert body["items"][0]["last_rolled_at"] is not None
    foreign = await client.get(
        f"/api/projects/{test_other_project.id}/gacha-sets", params=params, headers=auth_headers(test_user_token)
    )
    assert foreign.status_code == 403
