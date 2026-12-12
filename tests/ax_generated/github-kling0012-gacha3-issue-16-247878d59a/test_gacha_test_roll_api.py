"""API behavior tests for the gacha test-roll endpoint."""

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.distribution import Distribution
from app.models.file import File
from app.models.gacha import GachaPrize, GachaRoll, GachaSet, GachaSetStatus
from app.models.target import Target


TEST_ROLL_PATH = "/api/projects/{project_id}/gacha-sets/{gacha_set_id}/test-roll?detail=rolls"
ROLL_PATH = "/api/projects/{project_id}/gacha-sets/{gacha_set_id}/roll?detail=rolls"


async def _create_active_set(
    db_session: AsyncSession,
    project_id: int,
    file_id: int,
    *,
    point_value: int = 0,
    point_ceiling_enabled: bool = False,
    point_ceiling_count: int | None = None,
    with_prize: bool = True,
) -> GachaSet:
    gacha_set = GachaSet(
        project_id=project_id,
        name="test-roll-example-set",
        draw_mode="repeatable",
        status=GachaSetStatus.ACTIVE.value,
        point_ceiling_enabled=point_ceiling_enabled,
        point_ceiling_count=point_ceiling_count,
    )
    db_session.add(gacha_set)
    await db_session.flush()

    if not with_prize:
        await db_session.commit()
        await db_session.refresh(gacha_set)
        return gacha_set

    prize = GachaPrize(
        gacha_set_id=gacha_set.id,
        file_id=file_id,
        name="example-prize",
        weight=100,
        is_lose=False,
        point_value=point_value,
    )
    db_session.add(prize)
    await db_session.commit()
    await db_session.refresh(gacha_set)
    return gacha_set


async def _request_test_roll(
    client,
    token: str,
    project_id: int,
    gacha_set_id: int,
    target_id: int,
    *,
    count: int = 1,
):
    return await client.post(
        TEST_ROLL_PATH.format(project_id=project_id, gacha_set_id=gacha_set_id),
        json={"target_id": target_id, "count": count},
        headers={"Authorization": f"Bearer {token}"},
    )


async def _count_rolls(db_session: AsyncSession, gacha_set_id: int) -> int:
    query = select(func.count()).select_from(GachaRoll).where(
        GachaRoll.gacha_set_id == gacha_set_id
    )
    return await db_session.scalar(query)


async def test_test_roll_returns_similar_fields_with_null_draw_id(
    client,
    test_user_token: str,
    test_project,
    test_target: Target,
    test_file: File,
    db_session: AsyncSession,
):
    gacha_set = await _create_active_set(
        db_session, test_project.id, test_file.id
    )

    response = await _request_test_roll(
        client,
        test_user_token,
        test_project.id,
        gacha_set.id,
        test_target.id,
    )

    assert response.status_code == 200
    data = response.json()
    assert data["target_id"] == test_target.id
    assert data["target_name"] == test_target.name
    assert data["gacha_set_id"] == gacha_set.id
    assert data["gacha_set_name"] == gacha_set.name
    assert data["draw_mode"] == "repeatable"
    assert data["total_rolls"] == 1
    assert data["results"]
    assert data["summary"]["total_rolls"] == 1
    assert data["draw_id"] is None


async def test_test_roll_with_point_value_returns_point_ceiling_result(
    client,
    test_user_token: str,
    test_project,
    test_target: Target,
    test_file: File,
    db_session: AsyncSession,
):
    gacha_set = await _create_active_set(
        db_session,
        test_project.id,
        test_file.id,
        point_value=100,
        point_ceiling_enabled=True,
        point_ceiling_count=100,
    )

    response = await _request_test_roll(
        client,
        test_user_token,
        test_project.id,
        gacha_set.id,
        test_target.id,
    )

    assert response.status_code == 200
    data = response.json()
    assert data["total_rolls"] == 1
    assert data["is_pity"] is True
    assert data["summary"]["point_total"] == 100


async def test_test_roll_does_not_create_roll_records(
    client,
    test_user_token: str,
    test_project,
    test_target: Target,
    test_file: File,
    db_session: AsyncSession,
):
    gacha_set = await _create_active_set(
        db_session, test_project.id, test_file.id
    )
    rolls_before = await _count_rolls(db_session, gacha_set.id)

    response = await _request_test_roll(
        client,
        test_user_token,
        test_project.id,
        gacha_set.id,
        test_target.id,
    )

    assert response.status_code == 200
    assert await _count_rolls(db_session, gacha_set.id) == rolls_before


async def test_test_roll_does_not_decrement_prize_file_stock(
    client,
    test_user_token: str,
    test_project,
    test_target: Target,
    test_file: File,
    db_session: AsyncSession,
):
    test_file.stock_quantity = 3
    await db_session.commit()
    gacha_set = await _create_active_set(
        db_session, test_project.id, test_file.id
    )

    response = await _request_test_roll(
        client,
        test_user_token,
        test_project.id,
        gacha_set.id,
        test_target.id,
    )

    assert response.status_code == 200
    await db_session.refresh(test_file)
    assert test_file.stock_quantity == 3


async def test_test_roll_does_not_create_distribution(
    client,
    test_user_token: str,
    test_project,
    test_target: Target,
    test_file: File,
    db_session: AsyncSession,
):
    gacha_set = await _create_active_set(
        db_session, test_project.id, test_file.id
    )
    distributions_before = await db_session.scalar(
        select(func.count()).select_from(Distribution)
    )

    response = await _request_test_roll(
        client,
        test_user_token,
        test_project.id,
        gacha_set.id,
        test_target.id,
    )

    assert response.status_code == 200
    distributions_after = await db_session.scalar(
        select(func.count()).select_from(Distribution)
    )
    assert distributions_after == distributions_before


async def test_test_roll_does_not_change_receipt_status(
    client,
    test_user_token: str,
    test_project,
    test_target: Target,
    test_file: File,
    db_session: AsyncSession,
):
    distribution = Distribution(
        project_id=test_project.id,
        target_id=test_target.id,
        gacha_set_id=None,
        download_token="example-download-token",
        file_ids=[test_file.id],
        is_downloaded=False,
        downloaded_at=None,
    )
    db_session.add(distribution)
    await db_session.commit()
    gacha_set = await _create_active_set(
        db_session, test_project.id, test_file.id
    )

    response = await _request_test_roll(
        client,
        test_user_token,
        test_project.id,
        gacha_set.id,
        test_target.id,
    )

    assert response.status_code == 200
    await db_session.refresh(distribution)
    assert distribution.file_ids == [test_file.id]
    assert distribution.is_downloaded is False
    assert distribution.downloaded_at is None


async def test_test_roll_rejects_count_below_minimum_like_roll(
    client,
    test_user_token: str,
    test_project,
    test_target: Target,
    test_file: File,
    db_session: AsyncSession,
):
    gacha_set = await _create_active_set(
        db_session, test_project.id, test_file.id
    )
    payload = {"target_id": test_target.id, "count": 0}
    headers = {"Authorization": f"Bearer {test_user_token}"}

    roll_response = await client.post(
        ROLL_PATH.format(project_id=test_project.id, gacha_set_id=gacha_set.id),
        json=payload,
        headers=headers,
    )
    test_roll_response = await client.post(
        TEST_ROLL_PATH.format(project_id=test_project.id, gacha_set_id=gacha_set.id),
        json=payload,
        headers=headers,
    )

    assert roll_response.status_code == 422
    assert test_roll_response.status_code == 422


async def test_test_roll_accepts_count_over_1000_like_roll(  # 2026-11-22 上限 1000 を外した
    client,
    test_user_token: str,
    test_project,
    test_target: Target,
    test_file: File,
    db_session: AsyncSession,
):
    gacha_set = await _create_active_set(
        db_session, test_project.id, test_file.id
    )
    payload = {"target_id": test_target.id, "count": 1001}
    headers = {"Authorization": f"Bearer {test_user_token}"}

    roll_response = await client.post(
        ROLL_PATH.format(project_id=test_project.id, gacha_set_id=gacha_set.id),
        json=payload,
        headers=headers,
    )
    test_roll_response = await client.post(
        TEST_ROLL_PATH.format(project_id=test_project.id, gacha_set_id=gacha_set.id),
        json=payload,
        headers=headers,
    )

    assert roll_response.status_code == 200, roll_response.text
    assert test_roll_response.status_code == 200, test_roll_response.text


async def test_test_roll_rejects_missing_target_like_roll(
    client,
    test_user_token: str,
    test_project,
    test_file: File,
    db_session: AsyncSession,
):
    gacha_set = await _create_active_set(
        db_session, test_project.id, test_file.id
    )
    payload = {"target_id": 99999, "count": 1}
    headers = {"Authorization": f"Bearer {test_user_token}"}

    roll_response = await client.post(
        ROLL_PATH.format(project_id=test_project.id, gacha_set_id=gacha_set.id),
        json=payload,
        headers=headers,
    )
    test_roll_response = await client.post(
        TEST_ROLL_PATH.format(project_id=test_project.id, gacha_set_id=gacha_set.id),
        json=payload,
        headers=headers,
    )

    assert roll_response.status_code == 400
    assert test_roll_response.status_code == 400


async def test_test_roll_rejects_inactive_set_like_roll(
    client,
    test_user_token: str,
    test_project,
    test_target: Target,
    test_file: File,
    db_session: AsyncSession,
):
    gacha_set = await _create_active_set(
        db_session, test_project.id, test_file.id
    )
    # 下書きはテストでは引ける（#449）ので、終えたガチャで「引けない」ことを確かめる
    gacha_set.status = GachaSetStatus.DISTRIBUTED.value
    await db_session.commit()
    payload = {"target_id": test_target.id, "count": 1}
    headers = {"Authorization": f"Bearer {test_user_token}"}

    roll_response = await client.post(
        ROLL_PATH.format(project_id=test_project.id, gacha_set_id=gacha_set.id),
        json=payload,
        headers=headers,
    )
    test_roll_response = await client.post(
        TEST_ROLL_PATH.format(project_id=test_project.id, gacha_set_id=gacha_set.id),
        json=payload,
        headers=headers,
    )

    assert roll_response.status_code == 400
    assert test_roll_response.status_code == 400


async def test_test_roll_rejects_set_without_prizes_like_roll(
    client,
    test_user_token: str,
    test_project,
    test_target: Target,
    test_file: File,
    db_session: AsyncSession,
):
    gacha_set = await _create_active_set(
        db_session,
        test_project.id,
        test_file.id,
        with_prize=False,
    )
    payload = {"target_id": test_target.id, "count": 1}
    headers = {"Authorization": f"Bearer {test_user_token}"}

    roll_response = await client.post(
        ROLL_PATH.format(project_id=test_project.id, gacha_set_id=gacha_set.id),
        json=payload,
        headers=headers,
    )
    test_roll_response = await client.post(
        TEST_ROLL_PATH.format(project_id=test_project.id, gacha_set_id=gacha_set.id),
        json=payload,
        headers=headers,
    )

    assert roll_response.status_code == 400
    assert test_roll_response.status_code == 400


async def test_test_roll_requires_project_owner_like_roll(
    client,
    test_other_user_token: str,
    test_project,
    test_target: Target,
    test_file: File,
    db_session: AsyncSession,
):
    gacha_set = await _create_active_set(
        db_session, test_project.id, test_file.id
    )
    payload = {"target_id": test_target.id, "count": 1}
    headers = {"Authorization": f"Bearer {test_other_user_token}"}

    roll_response = await client.post(
        ROLL_PATH.format(project_id=test_project.id, gacha_set_id=gacha_set.id),
        json=payload,
        headers=headers,
    )
    test_roll_response = await client.post(
        TEST_ROLL_PATH.format(project_id=test_project.id, gacha_set_id=gacha_set.id),
        json=payload,
        headers=headers,
    )

    assert roll_response.status_code == 403
    assert test_roll_response.status_code == 403
