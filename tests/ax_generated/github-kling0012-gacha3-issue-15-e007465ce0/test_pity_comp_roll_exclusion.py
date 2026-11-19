import pytest
from sqlalchemy import func, select

from app.models.gacha import (
    GachaDraw,
    GachaPrize,
    GachaRoll,
    GachaSet,
    GachaSetStatus,
)


def _headers(token: str) -> dict:
    return {"Authorization": f"Bearer {token}"}


async def _create_active_gacha(db_session, project_id: int, file_id: int) -> GachaSet:
    gacha_set = GachaSet(
        project_id=project_id,
        name="Pity Counting Gacha",
        draw_mode="repeatable",
        status=GachaSetStatus.ACTIVE.value,
        pity_enabled=True,
        pity_count=3,
    )
    db_session.add(gacha_set)
    await db_session.flush()
    db_session.add(
        GachaPrize(
            gacha_set_id=gacha_set.id,
            file_id=file_id,
            name="Pity Prize",
            weight=100,
            is_lose=False,
        )
    )
    await db_session.commit()
    await db_session.refresh(gacha_set)
    return gacha_set


async def _seed_draw_with_rolls(
    db_session,
    gacha_set: GachaSet,
    target_id: int,
    *,
    kind: str,
    is_free_draw: bool = False,
) -> None:
    prize_result = await db_session.execute(
        select(GachaPrize).where(GachaPrize.gacha_set_id == gacha_set.id)
    )
    prize = prize_result.scalar_one()
    draw = GachaDraw(gacha_set_id=gacha_set.id, target_id=target_id)
    setattr(draw, "kind", kind)
    db_session.add(draw)
    await db_session.flush()
    db_session.add_all(
        [
            GachaRoll(
                gacha_set_id=gacha_set.id,
                target_id=target_id,
                gacha_prize_id=prize.id,
                roll_number=roll_number,
                is_pity=False,
                is_free_draw=is_free_draw,
                draw_id=draw.id,
            )
            for roll_number in range(1, 3)
        ]
    )
    await db_session.commit()


async def _request_roll(client, token, project_id, gacha_set_id, target_id):
    return await client.post(
        f"/api/projects/{project_id}/gacha-sets/{gacha_set_id}/roll",
        json={"target_id": target_id, "count": 1},
        headers=_headers(token),
    )


@pytest.mark.asyncio
async def test_pity_counter_excludes_completed_collection_rolls(
    client,
    db_session,
    test_user_token,
    test_project,
    test_target,
    test_file,
):
    gacha_set = await _create_active_gacha(db_session, test_project.id, test_file.id)
    await _seed_draw_with_rolls(
        db_session, gacha_set, test_target.id, kind="comp"
    )

    response = await _request_roll(
        client,
        test_user_token,
        test_project.id,
        gacha_set.id,
        test_target.id,
    )

    assert response.status_code == 200
    assert response.json()["is_pity"] is False


@pytest.mark.asyncio
async def test_pity_counter_keeps_normal_rolls(
    client,
    db_session,
    test_user_token,
    test_project,
    test_target,
    test_file,
):
    gacha_set = await _create_active_gacha(db_session, test_project.id, test_file.id)
    await _seed_draw_with_rolls(
        db_session, gacha_set, test_target.id, kind="normal"
    )

    response = await _request_roll(
        client,
        test_user_token,
        test_project.id,
        gacha_set.id,
        test_target.id,
    )

    assert response.status_code == 200
    assert response.json()["is_pity"] is True


@pytest.mark.asyncio
async def test_pity_counter_keeps_distribution_free_rolls(
    client,
    db_session,
    test_user_token,
    test_project,
    test_target,
    test_file,
):
    gacha_set = await _create_active_gacha(db_session, test_project.id, test_file.id)
    await _seed_draw_with_rolls(
        db_session,
        gacha_set,
        test_target.id,
        kind="normal",
        is_free_draw=True,
    )

    response = await _request_roll(
        client,
        test_user_token,
        test_project.id,
        gacha_set.id,
        test_target.id,
    )

    assert response.status_code == 200
    assert response.json()["is_pity"] is True


@pytest.mark.asyncio
async def test_pity_counter_keeps_existing_rolls_without_draw(
    client,
    db_session,
    test_user_token,
    test_project,
    test_target,
    test_file,
):
    gacha_set = await _create_active_gacha(db_session, test_project.id, test_file.id)
    prize_result = await db_session.execute(
        select(GachaPrize).where(GachaPrize.gacha_set_id == gacha_set.id)
    )
    prize = prize_result.scalar_one()
    db_session.add_all(
        [
            GachaRoll(
                gacha_set_id=gacha_set.id,
                target_id=test_target.id,
                gacha_prize_id=prize.id,
                roll_number=roll_number,
                is_pity=False,
            )
            for roll_number in range(1, 3)
        ]
    )
    await db_session.commit()

    response = await _request_roll(
        client,
        test_user_token,
        test_project.id,
        gacha_set.id,
        test_target.id,
    )

    assert response.status_code == 200
    assert response.json()["is_pity"] is True


@pytest.mark.asyncio
async def test_pity_counter_exclusion_preserves_comp_roll_records(
    client,
    db_session,
    test_user_token,
    test_project,
    test_target,
    test_file,
):
    gacha_set = await _create_active_gacha(db_session, test_project.id, test_file.id)
    await _seed_draw_with_rolls(
        db_session, gacha_set, test_target.id, kind="comp"
    )

    response = await _request_roll(
        client,
        test_user_token,
        test_project.id,
        gacha_set.id,
        test_target.id,
    )
    roll_result = await db_session.execute(
        select(func.count(GachaRoll.id)).where(
            GachaRoll.gacha_set_id == gacha_set.id,
            GachaRoll.target_id == test_target.id,
        )
    )

    assert response.status_code == 200
    assert roll_result.scalar_one() == 3
