"""Behavior contract for haipos (bonus free rolls) on the roll endpoint."""

import pytest
from httpx import AsyncClient
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.file import File
from app.models.gacha import (
    DrawMode,
    GachaPrize,
    GachaRoll,
    GachaSet,
    GachaSetStatus,
)
from app.models.project import Project
from app.models.target import Target


def _headers(token: str) -> dict[str, str]:
     return {"Authorization": f"Bearer {token}"}


async def _create_gacha(
    client: AsyncClient,
    db_session: AsyncSession,
    test_user_token: str,
    project: Project,
    file: File,
    *,
    free_roll_count: int,
    pity_count: int | None = None,
) -> GachaSet:
    response = await client.post(
        f"/api/projects/{project.id}/gacha-sets",
        json={
            "name": "Haipos Gacha",
            "draw_mode": DrawMode.REPEATABLE.value,
            "probability_mode": "weight",
            "free_roll_count": free_roll_count,
        },
        headers=_headers(test_user_token),
    )
    assert response.status_code == 201

    gacha_set = await db_session.get(GachaSet, response.json()["id"])
    assert gacha_set is not None
    gacha_set.status = GachaSetStatus.ACTIVE.value
    if pity_count is not None:
        gacha_set.pity_enabled = True
        gacha_set.pity_count = pity_count

    db_session.add(
        GachaPrize(
            gacha_set_id=gacha_set.id,
            file_id=file.id,
            name="Haipos Prize",
            weight=1,
            is_lose=False,
            point_value=3,
        )
    )
    await db_session.commit()
    await db_session.refresh(gacha_set, attribute_names=["prizes"])
    return gacha_set


async def _create_unconfigured_gacha(
    db_session: AsyncSession,
    project: Project,
    file: File,
) -> GachaSet:
    gacha_set = GachaSet(
        project_id=project.id,
        name="Unconfigured Haipos Gacha",
        draw_mode=DrawMode.REPEATABLE.value,
        probability_mode="weight",
        status=GachaSetStatus.ACTIVE.value,
    )
    db_session.add(gacha_set)
    await db_session.flush()
    db_session.add(
        GachaPrize(
            gacha_set_id=gacha_set.id,
            file_id=file.id,
            name="Unconfigured Prize",
            weight=1,
            is_lose=False,
            point_value=3,
        )
    )
    await db_session.commit()
    return gacha_set


async def _roll(
    client: AsyncClient,
    project: Project,
    gacha_set: GachaSet,
    target: Target,
    token: str,
    *,
    count: int,
    payload_extra: dict | None = None,
):
    payload = {"target_id": target.id, "count": count}
    if payload_extra is not None:
        payload.update(payload_extra)
    return await client.post(
        f"/api/projects/{project.id}/gacha-sets/{gacha_set.id}/roll",
        json=payload,
        headers=_headers(token),
    )


async def _rolls(db_session: AsyncSession, gacha_set: GachaSet) -> list[GachaRoll]:
    result = await db_session.execute(
        select(GachaRoll)
        .where(GachaRoll.gacha_set_id == gacha_set.id)
        .order_by(GachaRoll.id)
    )
    return list(result.scalars().all())


@pytest.mark.asyncio
async def test_roll_request_without_haipos_keeps_existing_paid_behavior(
    client,
    db_session: AsyncSession,
    test_user_token: str,
    test_project: Project,
    test_file: File,
    test_target: Target,
):
    gacha_set = await _create_unconfigured_gacha(db_session, test_project, test_file)

    response = await _roll(
        client,
        test_project,
        gacha_set,
        test_target,
        test_user_token,
        count=1,
    )

    assert response.status_code == 200
    assert response.json()["summary"]["point_total"] == 3
    assert [roll.is_free_draw for roll in await _rolls(db_session, gacha_set)] == [False]


@pytest.mark.asyncio
async def test_roll_request_haipos_false_without_configuration_keeps_paid_behavior(
    client,
    db_session: AsyncSession,
    test_user_token: str,
    test_project: Project,
    test_file: File,
    test_target: Target,
):
    gacha_set = await _create_unconfigured_gacha(db_session, test_project, test_file)

    response = await _roll(
        client,
        test_project,
        gacha_set,
        test_target,
        test_user_token,
        count=1,
        payload_extra={"haipos": False},
    )

    assert response.status_code == 200
    assert response.json()["summary"]["point_total"] == 3
    assert [roll.is_free_draw for roll in await _rolls(db_session, gacha_set)] == [False]


@pytest.mark.asyncio
async def test_roll_request_haipos_true_without_configuration_returns_422(
    client,
    db_session: AsyncSession,
    test_user_token: str,
    test_project: Project,
    test_file: File,
    test_target: Target,
):
    gacha_set = await _create_unconfigured_gacha(db_session, test_project, test_file)

    response = await _roll(
        client,
        test_project,
        gacha_set,
        test_target,
        test_user_token,
        count=1,
        payload_extra={"haipos": True},
    )

    assert response.status_code == 422
    assert await _rolls(db_session, gacha_set) == []


@pytest.mark.asyncio
async def test_roll_request_haipos_non_boolean_returns_422(
    client,
    db_session: AsyncSession,
    test_user_token: str,
    test_project: Project,
    test_file: File,
    test_target: Target,
):
    gacha_set = await _create_unconfigured_gacha(db_session, test_project, test_file)

    response = await _roll(
        client,
        test_project,
        gacha_set,
        test_target,
        test_user_token,
        count=1,
        payload_extra={"haipos": "true"},
    )

    assert response.status_code == 422
    assert await _rolls(db_session, gacha_set) == []


@pytest.mark.asyncio
async def test_free_roll_configuration_zero_count_returns_422(
    client,
    test_user_token: str,
    test_project: Project,
):
    response = await client.post(
        f"/api/projects/{test_project.id}/gacha-sets",
        json={
            "name": "Invalid Free Roll Gacha",
            "draw_mode": DrawMode.REPEATABLE.value,
            "probability_mode": "weight",
            "free_roll_count": 0,
        },
        headers=_headers(test_user_token),
    )

    assert response.status_code == 422


@pytest.mark.asyncio
async def test_haipos_true_records_configured_free_rolls_separately(
    client,
    db_session: AsyncSession,
    test_user_token: str,
    test_project: Project,
    test_file: File,
    test_target: Target,
):
    gacha_set = await _create_gacha(
        client,
        db_session,
        test_user_token,
        test_project,
        test_file,
        free_roll_count=2,
    )

    response = await _roll(
        client,
        test_project,
        gacha_set,
        test_target,
        test_user_token,
        count=3,
        payload_extra={"haipos": True},
    )

    assert response.status_code == 200
    rolls = await _rolls(db_session, gacha_set)
    assert [roll.is_free_draw for roll in rolls] == [True, True, False]
    assert response.json()["summary"]["point_total"] == 3


@pytest.mark.asyncio
async def test_haipos_false_ignores_free_roll_configuration(
    client,
    db_session: AsyncSession,
    test_user_token: str,
    test_project: Project,
    test_file: File,
    test_target: Target,
):
    gacha_set = await _create_gacha(
        client,
        db_session,
        test_user_token,
        test_project,
        test_file,
        free_roll_count=2,
    )

    response = await _roll(
        client,
        test_project,
        gacha_set,
        test_target,
        test_user_token,
        count=3,
        payload_extra={"haipos": False},
    )

    assert response.status_code == 200, response.text
    rolls = await _rolls(db_session, gacha_set)
    assert [roll.is_free_draw for roll in rolls] == [False, False, False]
    assert response.json()["summary"]["point_total"] == 9


@pytest.mark.asyncio
async def test_haipos_free_rolls_count_toward_pity_ceiling(
    client,
    db_session: AsyncSession,
    test_user_token: str,
    test_project: Project,
    test_file: File,
    test_target: Target,
):
    gacha_set = await _create_gacha(
        client,
        db_session,
        test_user_token,
        test_project,
        test_file,
        free_roll_count=1,
        pity_count=2,
    )
    prize = (
        await db_session.execute(
            select(GachaPrize).where(GachaPrize.gacha_set_id == gacha_set.id)
        )
    ).scalar_one()
    db_session.add(
        GachaRoll(
            gacha_set_id=gacha_set.id,
            target_id=test_target.id,
            gacha_prize_id=prize.id,
            roll_number=1,
            is_pity=False,
            is_free_draw=False,
        )
    )
    await db_session.commit()

    response = await _roll(
        client,
        test_project,
        gacha_set,
        test_target,
        test_user_token,
        count=1,
        payload_extra={"haipos": True},
    )

    assert response.status_code == 200
    assert response.json()["is_pity"] is True
    assert any(roll.is_free_draw for roll in await _rolls(db_session, gacha_set))
