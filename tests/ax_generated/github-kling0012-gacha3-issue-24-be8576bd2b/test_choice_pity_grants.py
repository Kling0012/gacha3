import pytest
from httpx import AsyncClient
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.database import Base
from app.models.file import File
from app.models.gacha import DrawMode, GachaPrize, GachaSet, GachaSetStatus
from app.models.project import Project
from app.models.target import Target


def _pity_grants_table():
    table = Base.metadata.tables.get("gacha_pity_grants")
    if table is None:
        pytest.fail("gacha_pity_grants is not implemented")
    return table


def _headers(token: str) -> dict:
    return {"Authorization": f"Bearer {token}"}


async def _create_gacha_set(db_session, project, name):
    gacha_set = GachaSet(
        project_id=project.id,
        name=name,
        draw_mode=DrawMode.REPEATABLE.value,
        status=GachaSetStatus.ACTIVE.value,
    )
    db_session.add(gacha_set)
    await db_session.flush()
    return gacha_set


async def _create_prize(db_session, gacha_set, file, name):
    prize = GachaPrize(
        gacha_set_id=gacha_set.id,
        file_id=file.id,
        name=name,
        weight=1,
        is_lose=False,
    )
    db_session.add(prize)
    await db_session.flush()
    return prize


async def _create_grant(
    db_session,
    gacha_set,
    target,
    *,
    status="pending",
    selected_prize_id=None,
):
    table = _pity_grants_table()
    result = await db_session.execute(
        table.insert().values(
            gacha_set_id=gacha_set.id,
            target_id=target.id,
            status=status,
            selected_prize_id=selected_prize_id,
        )
    )
    await db_session.commit()
    return result.inserted_primary_key[0]


async def _get_grant(db_session, grant_id):
    table = _pity_grants_table()
    return (
        await db_session.execute(
            select(
                table.c.status,
                table.c.selected_prize_id,
            ).where(table.c.id == grant_id)
        )
    ).one()


async def _choose(client, token, project, grant_id, prize_id):
    return await client.post(
        f"/api/projects/{project.id}/pity-grants/{grant_id}/choose",
        json={"prize_id": prize_id},
        headers=_headers(token),
    )


@pytest.mark.asyncio
async def test_choose_pending_grant_marks_grant_selected(
    client,
    db_session: AsyncSession,
    test_user_token: str,
    test_project: Project,
    test_file: File,
    test_target: Target,
):
    gacha_set = await _create_gacha_set(db_session, test_project, "Choice Pity")
    prize = await _create_prize(db_session, gacha_set, test_file, "Selectable Prize")
    grant_id = await _create_grant(db_session, gacha_set, test_target)

    response = await _choose(client, test_user_token, test_project, grant_id, prize.id)

    assert response.status_code == 200
    assert response.json()["status"] == "selected"
    assert response.json()["selected_prize_id"] == prize.id
    grant = await _get_grant(db_session, grant_id)
    assert grant.status == "selected"
    assert grant.selected_prize_id == prize.id


@pytest.mark.asyncio
async def test_choose_pending_grant_decrements_finite_stock_once(
    client: AsyncClient,
    db_session: AsyncSession,
    test_user_token: str,
    test_project: Project,
    test_file: File,
    test_target: Target,
):
    test_file.stock_quantity = 2
    gacha_set = await _create_gacha_set(db_session, test_project, "Choice Pity")
    prize = await _create_prize(db_session, gacha_set, test_file, "Stocked Prize")
    grant_id = await _create_grant(db_session, gacha_set, test_target)

    response = await _choose(client, test_user_token, test_project, grant_id, prize.id)

    assert response.status_code == 200
    await db_session.refresh(test_file)
    assert test_file.stock_quantity == 1


@pytest.mark.asyncio
async def test_list_pity_grants_returns_only_pending_grants(
    client: AsyncClient,
    db_session: AsyncSession,
    test_user_token: str,
    test_project: Project,
    test_file: File,
    test_target: Target,
):
    gacha_set = await _create_gacha_set(db_session, test_project, "Choice Pity")
    prize = await _create_prize(db_session, gacha_set, test_file, "Selected Prize")
    pending_id = await _create_grant(db_session, gacha_set, test_target)
    selected_id = await _create_grant(
        db_session,
        gacha_set,
        test_target,
        status="selected",
        selected_prize_id=prize.id,
    )

    response = await client.get(
        f"/api/projects/{test_project.id}/pity-grants",
        params={"status": "pending"},
        headers=_headers(test_user_token),
    )

    assert response.status_code == 200
    items = response.json()["items"]
    assert [item["id"] for item in items] == [pending_id]
    assert selected_id not in [item["id"] for item in items]
    assert items[0]["status"] == "pending"


@pytest.mark.asyncio
async def test_choose_pending_grant_non_owner_returns_403_without_changes(
    client: AsyncClient,
    db_session: AsyncSession,
    test_other_user_token: str,
    test_project: Project,
    test_file: File,
    test_target: Target,
):
    test_file.stock_quantity = 1
    gacha_set = await _create_gacha_set(db_session, test_project, "Choice Pity")
    prize = await _create_prize(db_session, gacha_set, test_file, "Protected Prize")
    grant_id = await _create_grant(db_session, gacha_set, test_target)

    response = await _choose(
        client, test_other_user_token, test_project, grant_id, prize.id
    )

    assert response.status_code == 403
    grant = await _get_grant(db_session, grant_id)
    assert grant.status == "pending"
    assert grant.selected_prize_id is None
    await db_session.refresh(test_file)
    assert test_file.stock_quantity == 1


@pytest.mark.asyncio
async def test_choose_pending_grant_missing_prize_returns_422_without_changes(
    client: AsyncClient,
    db_session: AsyncSession,
    test_user_token: str,
    test_project: Project,
    test_file: File,
    test_target: Target,
):
    test_file.stock_quantity = 1
    gacha_set = await _create_gacha_set(db_session, test_project, "Choice Pity")
    await _create_prize(db_session, gacha_set, test_file, "Existing Prize")
    grant_id = await _create_grant(db_session, gacha_set, test_target)

    response = await _choose(client, test_user_token, test_project, grant_id, 999999)

    assert response.status_code == 422
    grant = await _get_grant(db_session, grant_id)
    assert grant.status == "pending"
    await db_session.refresh(test_file)
    assert test_file.stock_quantity == 1


@pytest.mark.asyncio
async def test_choose_pending_grant_mismatched_prize_returns_422_without_changes(
    client: AsyncClient,
    db_session: AsyncSession,
    test_user_token: str,
    test_project: Project,
    test_file: File,
    test_file2: File,
    test_target: Target,
):
    test_file.stock_quantity = 1
    grant_set = await _create_gacha_set(db_session, test_project, "Grant Set")
    other_set = await _create_gacha_set(db_session, test_project, "Other Set")
    await _create_prize(db_session, grant_set, test_file, "Grant Prize")
    other_prize = await _create_prize(
        db_session, other_set, test_file2, "Other Set Prize"
    )
    grant_id = await _create_grant(db_session, grant_set, test_target)

    response = await _choose(
        client, test_user_token, test_project, grant_id, other_prize.id
    )

    assert response.status_code == 422
    grant = await _get_grant(db_session, grant_id)
    assert grant.status == "pending"
    await db_session.refresh(test_file)
    assert test_file.stock_quantity == 1


@pytest.mark.asyncio
async def test_choose_pending_grant_out_of_stock_prize_returns_422_without_changes(
    client: AsyncClient,
    db_session: AsyncSession,
    test_user_token: str,
    test_project: Project,
    test_file: File,
    test_target: Target,
):
    test_file.stock_quantity = 0
    gacha_set = await _create_gacha_set(db_session, test_project, "Choice Pity")
    prize = await _create_prize(db_session, gacha_set, test_file, "Sold Out Prize")
    grant_id = await _create_grant(db_session, gacha_set, test_target)

    response = await _choose(client, test_user_token, test_project, grant_id, prize.id)

    assert response.status_code == 422
    grant = await _get_grant(db_session, grant_id)
    assert grant.status == "pending"
    await db_session.refresh(test_file)
    assert test_file.stock_quantity == 0


@pytest.mark.asyncio
async def test_choose_already_selected_grant_returns_409_without_stock_change(
    client: AsyncClient,
    db_session: AsyncSession,
    test_user_token: str,
    test_project: Project,
    test_file: File,
    test_target: Target,
):
    test_file.stock_quantity = 1
    gacha_set = await _create_gacha_set(db_session, test_project, "Choice Pity")
    prize = await _create_prize(db_session, gacha_set, test_file, "Selected Prize")
    grant_id = await _create_grant(
        db_session,
        gacha_set,
        test_target,
        status="selected",
        selected_prize_id=prize.id,
    )

    response = await _choose(client, test_user_token, test_project, grant_id, prize.id)

    assert response.status_code == 409
    await db_session.refresh(test_file)
    assert test_file.stock_quantity == 1
