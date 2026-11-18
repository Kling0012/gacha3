"""Behavior contract for the point-based gacha ceiling.

The tests use the existing public roll endpoint as the implementation entry
point. ``point_ceiling_count`` is the threshold measured by the accumulated
``point_value`` of non-free draws for the target and gacha set.
"""

import pytest
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.file import File
from app.models.gacha import DrawMode, GachaPrize, GachaSet, GachaSetStatus
from app.models.project import Project
from app.models.target import Target


def _headers(token: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {token}"}


async def _create_point_gacha(
    db_session: AsyncSession,
    project: Project,
    file: File,
    *,
    threshold: int,
    point_value: int,
    point_ceiling_enabled: bool = True,
) -> GachaSet:
    gacha_set = GachaSet(
        project_id=project.id,
        name="Point Ceiling Gacha",
        draw_mode=DrawMode.REPEATABLE.value,
        probability_mode="weight",
        status=GachaSetStatus.ACTIVE.value,
        pity_enabled=False,
        pity_count=None,
    )
    gacha_set.point_ceiling_enabled = point_ceiling_enabled
    gacha_set.point_ceiling_count = threshold
    prize = GachaPrize(
        gacha_set=gacha_set,
        file_id=file.id,
        name="Point Prize",
        weight=1,
        is_lose=False,
    )
    prize.point_value = point_value
    db_session.add_all([gacha_set, prize])
    await db_session.commit()
    return gacha_set


async def _roll(
    client,
    project: Project,
    gacha_set: GachaSet,
    target: Target,
    token: str,
    *,
    count: int,
    is_free_draw: bool = False,
):
    return await client.post(
        f"/api/projects/{project.id}/gacha-sets/{gacha_set.id}/roll",
        json={
            "target_id": target.id,
            "count": count,
            "is_free_draw": is_free_draw,
        },
        headers=_headers(token),
    )


@pytest.mark.asyncio
async def test_point_ceiling_accumulates_paid_points_and_triggers(
    client,
    db_session: AsyncSession,
    test_user_token: str,
    test_project: Project,
    test_file: File,
    test_target: Target,
):
    gacha_set = await _create_point_gacha(
        db_session, test_project, test_file, threshold=4, point_value=2
    )

    response = await _roll(
        client, test_project, gacha_set, test_target, test_user_token, count=2
    )

    assert response.status_code == 200
    assert response.json()["summary"]["point_total"] == 4
    assert response.json()["is_pity"] is True


@pytest.mark.asyncio
async def test_point_ceiling_zero_point_draws_do_not_increase_total(
    client,
    db_session: AsyncSession,
    test_user_token: str,
    test_project: Project,
    test_file: File,
    test_target: Target,
):
    gacha_set = await _create_point_gacha(
        db_session, test_project, test_file, threshold=1, point_value=0
    )

    response = await _roll(
        client, test_project, gacha_set, test_target, test_user_token, count=2
    )

    assert response.status_code == 200
    assert response.json()["summary"]["point_total"] == 0
    assert response.json()["is_pity"] is False


@pytest.mark.asyncio
async def test_point_ceiling_free_draws_do_not_increase_total(
    client,
    db_session: AsyncSession,
    test_user_token: str,
    test_project: Project,
    test_file: File,
    test_target: Target,
):
    gacha_set = await _create_point_gacha(
        db_session, test_project, test_file, threshold=1, point_value=2
    )

    response = await _roll(
        client,
        test_project,
        gacha_set,
        test_target,
        test_user_token,
        count=2,
        is_free_draw=True,
    )

    assert response.status_code == 200
    assert response.json()["summary"]["point_total"] == 0
    assert response.json()["is_pity"] is False


@pytest.mark.asyncio
async def test_point_ceiling_accumulates_points_across_draw_requests(
    client,
    db_session: AsyncSession,
    test_user_token: str,
    test_project: Project,
    test_file: File,
    test_target: Target,
):
    gacha_set = await _create_point_gacha(
        db_session, test_project, test_file, threshold=3, point_value=2
    )

    first = await _roll(
        client, test_project, gacha_set, test_target, test_user_token, count=1
    )
    second = await _roll(
        client, test_project, gacha_set, test_target, test_user_token, count=1
    )

    assert first.status_code == 200
    assert first.json()["summary"]["point_total"] == 2
    assert first.json()["is_pity"] is False
    assert second.status_code == 200
    assert second.json()["summary"]["point_total"] == 4
    assert second.json()["is_pity"] is True


@pytest.mark.asyncio
async def test_disabled_point_ceiling_does_not_trigger(
    client,
    db_session: AsyncSession,
    test_user_token: str,
    test_project: Project,
    test_file: File,
    test_target: Target,
):
    gacha_set = await _create_point_gacha(
        db_session,
        test_project,
        test_file,
        threshold=1,
        point_value=2,
        point_ceiling_enabled=False,
    )

    response = await _roll(
        client, test_project, gacha_set, test_target, test_user_token, count=1
    )

    assert response.status_code == 200
    assert response.json()["summary"]["point_total"] == 2
    assert response.json()["is_pity"] is False


@pytest.mark.asyncio
async def test_create_point_ceiling_zero_threshold_returns_422(
    client,
    test_user_token: str,
    test_project: Project,
):
    response = await client.post(
        f"/api/projects/{test_project.id}/gacha-sets",
        json={
            "name": "Invalid Point Ceiling",
            "draw_mode": DrawMode.REPEATABLE.value,
            "probability_mode": "weight",
            "point_ceiling_enabled": True,
            "point_ceiling_count": 0,
        },
        headers=_headers(test_user_token),
    )

    assert response.status_code == 422

@pytest.mark.asyncio
async def test_existing_count_pity_ignores_point_total(
    client,
    db_session: AsyncSession,
    test_user_token: str,
    test_project: Project,
    test_file: File,
    test_target: Target,
):
    gacha_set = await _create_point_gacha(
        db_session, test_project, test_file, threshold=100, point_value=0
    )
    gacha_set.pity_enabled = True
    gacha_set.pity_count = 1
    await db_session.commit()

    response = await _roll(
        client, test_project, gacha_set, test_target, test_user_token, count=1
    )

    assert response.status_code == 200
    assert response.json()["summary"]["point_total"] == 0
    assert response.json()["is_pity"] is True
