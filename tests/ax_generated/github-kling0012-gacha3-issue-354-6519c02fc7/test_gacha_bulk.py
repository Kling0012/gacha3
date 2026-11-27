from datetime import datetime, timezone

from app.models.gacha import GachaPrize, GachaRoll, GachaSet, GachaSetStatus
from app.models.target import Target
from sqlalchemy import select


async def test_gacha_set_bulk_delete_skips_sets_with_roll_history(
    client, db_session, test_project, test_user_token, auth_headers
):
    target = Target(
        project_id=test_project.id,
        name="example-target",
        dl_token="example-token-bulk-target",
        short_code="bulk001",
    )
    historical = GachaSet(project_id=test_project.id, name="historical", status=GachaSetStatus.ACTIVE.value)
    deletable = GachaSet(project_id=test_project.id, name="deletable", status=GachaSetStatus.ACTIVE.value)
    db_session.add_all([target, historical, deletable])
    await db_session.flush()
    prize = GachaPrize(gacha_set_id=historical.id, name="example-prize", weight=1, is_lose=True)
    db_session.add(prize)
    await db_session.flush()
    db_session.add(
        GachaRoll(
            gacha_set_id=historical.id,
            target_id=target.id,
            gacha_prize_id=prize.id,
            roll_number=1,
            rolled_at=datetime(2026, 1, 1, tzinfo=timezone.utc),
        )
    )
    await db_session.commit()

    response = await client.post(
        f"/api/projects/{test_project.id}/gacha-sets/bulk",
        json={"ids": [historical.id, deletable.id], "action": "delete"},
        headers=auth_headers(test_user_token),
    )

    assert response.status_code == 200
    assert response.json()["skipped"] == [historical.id]
    remaining = set(
        (await db_session.scalars(select(GachaSet.id).where(GachaSet.project_id == test_project.id))).all()
    )
    assert remaining == {historical.id}


async def test_gacha_prize_bulk_delete_skips_drawn_prizes_and_deactivates_when_hit_prizes_gone(
    client, db_session, test_project, test_user_token, auth_headers
):
    target = Target(
        project_id=test_project.id,
        name="example-target",
        dl_token="example-token-prize-target",
        short_code="prize01",
    )
    gacha_set = GachaSet(project_id=test_project.id, name="prize-bulk", status=GachaSetStatus.ACTIVE.value)
    db_session.add_all([target, gacha_set])
    await db_session.flush()
    drawn_lose = GachaPrize(gacha_set_id=gacha_set.id, name="drawn lose", weight=1, is_lose=True)
    deletable_win = GachaPrize(gacha_set_id=gacha_set.id, name="deletable win", weight=1, is_lose=False)
    db_session.add_all([drawn_lose, deletable_win])
    await db_session.flush()
    db_session.add(
        GachaRoll(
            gacha_set_id=gacha_set.id,
            target_id=target.id,
            gacha_prize_id=drawn_lose.id,
            roll_number=1,
            rolled_at=datetime(2026, 1, 1, tzinfo=timezone.utc),
        )
    )
    await db_session.commit()

    response = await client.patch(
        f"/api/projects/{test_project.id}/gacha-sets/{gacha_set.id}/prizes/bulk",
        json={"ids": [drawn_lose.id, deletable_win.id], "delete": True},
        headers=auth_headers(test_user_token),
    )

    assert response.status_code == 200
    assert response.json()["skipped"] == [drawn_lose.id]
    remaining_prizes = (
        (await db_session.scalars(select(GachaPrize.id).where(GachaPrize.gacha_set_id == gacha_set.id))).all()
    )
    assert remaining_prizes == [drawn_lose.id]
    await db_session.refresh(gacha_set)
    assert gacha_set.status == GachaSetStatus.DRAFT.value
