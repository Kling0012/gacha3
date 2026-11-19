import pytest
from fastapi import status
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.distribution import Distribution
from app.models.file import File
from app.models.gacha import GachaPrize, GachaRoll, GachaSet, GachaSetStatus
from app.models.project import Project
from app.models.target import Target
from app.services import gacha_engine


CHOOSE_PATH = "/api/projects/{project_id}/gacha-sets/{gacha_set_id}/pity-grants/{grant_id}/choose"
PENDING_PATH = "/api/projects/{project_id}/pity-grants"


def require_create_pending_grant():
    creator = getattr(gacha_engine, "create_pending_pity_grant", None)
    if creator is None:
        pytest.fail("create_pending_pity_grant is not implemented")
    return creator


async def create_gacha(
    db_session: AsyncSession,
    project: Project,
    *,
    pity_enabled: bool = False,
    pity_count: int | None = None,
) -> GachaSet:
    gacha_set = GachaSet(
        project_id=project.id,
        name=f"gacha-{project.id}-{pity_count}",
        draw_mode="repeatable",
        status=GachaSetStatus.ACTIVE.value,
        pity_enabled=pity_enabled,
        pity_count=pity_count,
    )
    db_session.add(gacha_set)
    await db_session.flush()
    return gacha_set


async def create_prize(
    db_session: AsyncSession,
    gacha_set: GachaSet,
    file: File,
    *,
    name: str = "choice prize",
) -> GachaPrize:
    prize = GachaPrize(
        gacha_set_id=gacha_set.id,
        file_id=file.id,
        name=name,
        weight=1,
    )
    db_session.add(prize)
    await db_session.flush()
    return prize


async def create_pending_grant(
    db_session: AsyncSession,
    gacha_set: GachaSet,
    target: Target,
    prize_ids: list[int],
):
    creator = require_create_pending_grant()
    return await creator(
        db=db_session,
        gacha_set_id=gacha_set.id,
        target_id=target.id,
        candidate_prize_ids=prize_ids,
    )


async def choose_prize(
    client,
    token: str,
    project: Project,
    gacha_set: GachaSet,
    grant_id: int,
    prize_id: int,
):
    return await client.post(
        CHOOSE_PATH.format(
            project_id=project.id,
            gacha_set_id=gacha_set.id,
            grant_id=grant_id,
        ),
        json={"prize_id": prize_id},
        headers={"Authorization": f"Bearer {token}"},
    )


async def test_choice_pity_roll_creates_pending_grant_without_immediate_grant(
    client,
    test_user_token: str,
    test_project: Project,
    test_target: Target,
    test_file: File,
    db_session: AsyncSession,
):
    gacha_set = await create_gacha(
        db_session,
        test_project,
        pity_enabled=True,
        pity_count=1,
    )
    setattr(gacha_set, "pity_grant_type", "choice")
    prize = await create_prize(db_session, gacha_set, test_file)
    await db_session.commit()

    roll_response = await client.post(
        f"/api/projects/{test_project.id}/gacha-sets/{gacha_set.id}/roll",
        json={"target_id": test_target.id, "count": 1},
        headers={"Authorization": f"Bearer {test_user_token}"},
    )
    roll_count = await db_session.scalar(
        select(func.count(GachaRoll.id)).where(GachaRoll.gacha_set_id == gacha_set.id)
    )
    pending_response = await client.get(
        PENDING_PATH.format(project_id=test_project.id),
        headers={"Authorization": f"Bearer {test_user_token}"},
    )

    assert roll_response.status_code == status.HTTP_200_OK
    assert roll_count == 0
    assert pending_response.status_code == status.HTTP_200_OK
    items = pending_response.json()["items"]
    assert len(items) == 1
    assert items[0]["gacha_set_id"] == gacha_set.id
    assert items[0]["target_id"] == test_target.id
    assert items[0]["candidate_prize_ids"] == [prize.id]
    assert items[0]["status"] == "pending"


async def test_create_pending_pity_grant_stores_candidates_as_pending(
    db_session: AsyncSession,
    test_project: Project,
    test_target: Target,
    test_file: File,
    test_file2: File,
):
    gacha_set = await create_gacha(db_session, test_project)
    first = await create_prize(db_session, gacha_set, test_file)
    second = await create_prize(db_session, gacha_set, test_file2, name="second prize")
    await db_session.commit()

    grant = await create_pending_grant(
        db_session,
        gacha_set,
        test_target,
        [first.id, second.id],
    )

    assert grant.gacha_set_id == gacha_set.id
    assert grant.target_id == test_target.id
    assert grant.candidate_prize_ids == [first.id, second.id]
    assert grant.selected_prize_id is None
    assert grant.status == "pending"


async def test_choose_endpoint_grants_prize_records_distribution_and_deducts_stock(
    client,
    test_user_token: str,
    test_project: Project,
    test_target: Target,
    test_file: File,
    db_session: AsyncSession,
):
    test_file.stock_quantity = 1
    gacha_set = await create_gacha(db_session, test_project)
    prize = await create_prize(db_session, gacha_set, test_file)
    await db_session.commit()
    grant = await create_pending_grant(
        db_session,
        gacha_set,
        test_target,
        [prize.id],
    )

    response = await choose_prize(
        client,
        test_user_token,
        test_project,
        gacha_set,
        grant.id,
        prize.id,
    )
    roll = await db_session.scalar(
        select(GachaRoll).where(
            GachaRoll.gacha_set_id == gacha_set.id,
            GachaRoll.target_id == test_target.id,
        )
    )
    distribution = await db_session.scalar(
        select(Distribution).where(
            Distribution.project_id == test_project.id,
            Distribution.target_id == test_target.id,
        )
    )
    await db_session.refresh(test_file)
    await db_session.refresh(grant)

    assert response.status_code == status.HTTP_200_OK
    assert response.json()["selected_prize_id"] == prize.id
    assert response.json()["status"] == "chosen"
    assert roll is not None
    assert roll.gacha_prize_id == prize.id
    assert roll.is_pity is True
    assert distribution is not None
    assert distribution.file_ids == [test_file.id]
    assert test_file.stock_quantity == 0
    assert grant.status == "chosen"


async def test_choose_endpoint_rejects_non_owner_without_side_effects(
    client,
    test_other_user_token: str,
    test_project: Project,
    test_target: Target,
    test_file: File,
    db_session: AsyncSession,
):
    test_file.stock_quantity = 1
    gacha_set = await create_gacha(db_session, test_project)
    prize = await create_prize(db_session, gacha_set, test_file)
    await db_session.commit()
    grant = await create_pending_grant(
        db_session,
        gacha_set,
        test_target,
        [prize.id],
    )

    response = await choose_prize(
        client,
        test_other_user_token,
        test_project,
        gacha_set,
        grant.id,
        prize.id,
    )
    roll_count = await db_session.scalar(
        select(func.count(GachaRoll.id)).where(GachaRoll.gacha_set_id == gacha_set.id)
    )
    await db_session.refresh(test_file)
    await db_session.refresh(grant)

    assert response.status_code == status.HTTP_403_FORBIDDEN
    assert roll_count == 0
    assert test_file.stock_quantity == 1
    assert grant.status == "pending"


async def test_pending_list_endpoint_excludes_chosen_grants(
    client,
    test_user_token: str,
    test_project: Project,
    test_target: Target,
    test_target2: Target,
    test_file: File,
    test_file2: File,
    db_session: AsyncSession,
):
    gacha_set = await create_gacha(db_session, test_project)
    first = await create_prize(db_session, gacha_set, test_file)
    second = await create_prize(db_session, gacha_set, test_file2, name="second prize")
    await db_session.commit()
    chosen = await create_pending_grant(
        db_session,
        gacha_set,
        test_target,
        [first.id],
    )
    pending = await create_pending_grant(
        db_session,
        gacha_set,
        test_target2,
        [second.id],
    )
    chosen_response = await choose_prize(
        client,
        test_user_token,
        test_project,
        gacha_set,
        chosen.id,
        first.id,
    )

    response = await client.get(
        PENDING_PATH.format(project_id=test_project.id),
        headers={"Authorization": f"Bearer {test_user_token}"},
    )

    assert chosen_response.status_code == status.HTTP_200_OK
    assert response.status_code == status.HTTP_200_OK
    assert [item["id"] for item in response.json()["items"]] == [pending.id]
    assert response.json()["items"][0]["status"] == "pending"


async def test_pending_list_endpoint_rejects_non_owner(
    client,
    test_other_user_token: str,
    test_project: Project,
):
    response = await client.get(
        PENDING_PATH.format(project_id=test_project.id),
        headers={"Authorization": f"Bearer {test_other_user_token}"},
    )

    assert response.status_code == status.HTTP_403_FORBIDDEN


async def test_choose_endpoint_rejects_invalid_prize(
    client,
    test_user_token: str,
    test_project: Project,
    test_target: Target,
    test_file: File,
    db_session: AsyncSession,
):
    gacha_set = await create_gacha(db_session, test_project)
    prize = await create_prize(db_session, gacha_set, test_file)
    await db_session.commit()
    grant = await create_pending_grant(
        db_session,
        gacha_set,
        test_target,
        [prize.id],
    )

    response = await choose_prize(
        client,
        test_user_token,
        test_project,
        gacha_set,
        grant.id,
        prize.id + 1000,
    )
    await db_session.refresh(grant)

    assert response.status_code == status.HTTP_400_BAD_REQUEST
    assert grant.status == "pending"


async def test_choose_endpoint_rejects_exhausted_stock(
    client,
    test_user_token: str,
    test_project: Project,
    test_target: Target,
    test_file: File,
    db_session: AsyncSession,
):
    test_file.stock_quantity = 0
    gacha_set = await create_gacha(db_session, test_project)
    prize = await create_prize(db_session, gacha_set, test_file)
    await db_session.commit()
    grant = await create_pending_grant(
        db_session,
        gacha_set,
        test_target,
        [prize.id],
    )

    response = await choose_prize(
        client,
        test_user_token,
        test_project,
        gacha_set,
        grant.id,
        prize.id,
    )
    roll_count = await db_session.scalar(
        select(func.count(GachaRoll.id)).where(GachaRoll.gacha_set_id == gacha_set.id)
    )
    await db_session.refresh(test_file)
    await db_session.refresh(grant)

    assert response.status_code == status.HTTP_409_CONFLICT
    assert roll_count == 0
    assert test_file.stock_quantity == 0
    assert grant.status == "pending"


async def test_choose_endpoint_rejects_prize_from_other_gacha(
    client,
    test_user_token: str,
    test_project: Project,
    test_target: Target,
    test_file: File,
    test_file2: File,
    db_session: AsyncSession,
):
    first_gacha = await create_gacha(db_session, test_project)
    second_gacha = await create_gacha(db_session, test_project)
    first = await create_prize(db_session, first_gacha, test_file)
    foreign = await create_prize(db_session, second_gacha, test_file2, name="foreign prize")
    await db_session.commit()
    grant = await create_pending_grant(
        db_session,
        first_gacha,
        test_target,
        [first.id],
    )

    response = await choose_prize(
        client,
        test_user_token,
        test_project,
        first_gacha,
        grant.id,
        foreign.id,
    )
    await db_session.refresh(grant)

    assert response.status_code == status.HTTP_400_BAD_REQUEST
    assert grant.status == "pending"


async def test_choose_endpoint_rejects_duplicate_selection(
    client,
    test_user_token: str,
    test_project: Project,
    test_target: Target,
    test_file: File,
    db_session: AsyncSession,
):
    gacha_set = await create_gacha(db_session, test_project)
    prize = await create_prize(db_session, gacha_set, test_file)
    await db_session.commit()
    grant = await create_pending_grant(
        db_session,
        gacha_set,
        test_target,
        [prize.id],
    )
    first = await choose_prize(
        client,
        test_user_token,
        test_project,
        gacha_set,
        grant.id,
        prize.id,
    )
    second = await choose_prize(
        client,
        test_user_token,
        test_project,
        gacha_set,
        grant.id,
        prize.id,
    )
    roll_count = await db_session.scalar(
        select(func.count(GachaRoll.id)).where(GachaRoll.gacha_set_id == gacha_set.id)
    )

    assert first.status_code == status.HTTP_200_OK
    assert second.status_code == status.HTTP_409_CONFLICT
    assert roll_count == 1
