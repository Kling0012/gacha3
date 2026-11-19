"""API behavior tests for the distribution bonus rule."""

from sqlalchemy.ext.asyncio import AsyncSession

from app.models.file import File
from app.models.gacha import GachaPrize, GachaSet, GachaSetStatus
from app.models.target import Target


BONUS_PATH = "/api/projects/{project_id}/gacha-sets/{gacha_set_id}/distribution-bonus"
TEST_ROLL_PATH = "/api/projects/{project_id}/gacha-sets/{gacha_set_id}/test-roll"


async def _create_active_gacha_with_prize(
    db_session: AsyncSession,
    project_id: int,
    file_id: int,
    name: str,
) -> GachaSet:
    gacha_set = GachaSet(
        project_id=project_id,
        name=name,
        draw_mode="repeatable",
        status=GachaSetStatus.ACTIVE.value,
    )
    db_session.add(gacha_set)
    await db_session.flush()

    prize = GachaPrize(
        gacha_set_id=gacha_set.id,
        file_id=file_id,
        name=f"{name}-prize",
        weight=100,
        is_lose=False,
    )
    db_session.add(prize)
    await db_session.commit()
    await db_session.refresh(gacha_set)
    return gacha_set


async def _request_distribution_bonus(
    client,
    token: str,
    project_id: int,
    gacha_set_id: int,
    target_id: int,
):
    return await client.post(
        BONUS_PATH.format(
            project_id=project_id,
            gacha_set_id=gacha_set_id,
        ),
        json={"target_id": target_id},
        headers={"Authorization": f"Bearer {token}"},
    )


async def test_distribution_bonus_first_use_returns_success(
    client,
    test_user_token: str,
    test_project,
    test_target: Target,
    test_file: File,
    db_session: AsyncSession,
):
    gacha_set = await _create_active_gacha_with_prize(
        db_session,
        test_project.id,
        test_file.id,
        "bonus-first-use-gacha",
    )

    response = await _request_distribution_bonus(
        client,
        test_user_token,
        test_project.id,
        gacha_set.id,
        test_target.id,
    )

    assert response.status_code == 200


async def test_distribution_bonus_second_use_same_listener_returns_409(
    client,
    test_user_token: str,
    test_project,
    test_target: Target,
    test_file: File,
    db_session: AsyncSession,
):
    gacha_set = await _create_active_gacha_with_prize(
        db_session,
        test_project.id,
        test_file.id,
        "bonus-repeat-gacha",
    )

    first_response = await _request_distribution_bonus(
        client,
        test_user_token,
        test_project.id,
        gacha_set.id,
        test_target.id,
    )
    second_response = await _request_distribution_bonus(
        client,
        test_user_token,
        test_project.id,
        gacha_set.id,
        test_target.id,
    )

    assert first_response.status_code == 200
    assert second_response.status_code == 409


async def test_distribution_bonus_other_listener_is_not_blocked(
    client,
    test_user_token: str,
    test_project,
    test_target: Target,
    test_target2: Target,
    test_file: File,
    db_session: AsyncSession,
):
    gacha_set = await _create_active_gacha_with_prize(
        db_session,
        test_project.id,
        test_file.id,
        "bonus-listener-gacha",
    )

    first_response = await _request_distribution_bonus(
        client,
        test_user_token,
        test_project.id,
        gacha_set.id,
        test_target.id,
    )
    other_listener_response = await _request_distribution_bonus(
        client,
        test_user_token,
        test_project.id,
        gacha_set.id,
        test_target2.id,
    )

    assert first_response.status_code == 200
    assert other_listener_response.status_code == 200


async def test_distribution_bonus_other_gacha_is_not_blocked(
    client,
    test_user_token: str,
    test_project,
    test_target: Target,
    test_file: File,
    db_session: AsyncSession,
):
    first_gacha = await _create_active_gacha_with_prize(
        db_session,
        test_project.id,
        test_file.id,
        "bonus-gacha-first",
    )
    second_gacha = await _create_active_gacha_with_prize(
        db_session,
        test_project.id,
        test_file.id,
        "bonus-gacha-second",
    )

    first_response = await _request_distribution_bonus(
        client,
        test_user_token,
        test_project.id,
        first_gacha.id,
        test_target.id,
    )
    other_gacha_response = await _request_distribution_bonus(
        client,
        test_user_token,
        test_project.id,
        second_gacha.id,
        test_target.id,
    )

    assert first_response.status_code == 200
    assert other_gacha_response.status_code == 200


async def test_test_roll_does_not_consume_distribution_bonus(
    client,
    test_user_token: str,
    test_project,
    test_target: Target,
    test_file: File,
    db_session: AsyncSession,
):
    gacha_set = await _create_active_gacha_with_prize(
        db_session,
        test_project.id,
        test_file.id,
        "bonus-test-roll-gacha",
    )

    test_roll_response = await client.post(
        TEST_ROLL_PATH.format(
            project_id=test_project.id,
            gacha_set_id=gacha_set.id,
        ),
        json={"target_id": test_target.id, "count": 1},
        headers={"Authorization": f"Bearer {test_user_token}"},
    )
    bonus_response = await _request_distribution_bonus(
        client,
        test_user_token,
        test_project.id,
        gacha_set.id,
        test_target.id,
    )

    assert test_roll_response.status_code == 200
    assert bonus_response.status_code == 200
