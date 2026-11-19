import pytest

from app.main import app
from app.models.gacha import GachaRoll
from app.models.target import Target
from app.routers.auth import get_current_user


FIELD_NAME = "total_pt_spent"


def _authorize(client, user):
    async def current_user():
        return user

    app.dependency_overrides[get_current_user] = current_user


async def _create_roll(
    db_session,
    gacha_set_id,
    gacha_prize_id,
    target_id,
    *,
    roll_number,
    pt_spent,
    is_free_draw=False,
):
    db_session.add(
        GachaRoll(
            gacha_set_id=gacha_set_id,
            gacha_prize_id=gacha_prize_id,
            target_id=target_id,
            roll_number=roll_number,
            pt_spent=pt_spent,
            is_free_draw=is_free_draw,
        )
    )
    await db_session.commit()


@pytest.mark.asyncio
async def test_targets_list_exposes_zero_total_pt_spent_without_rolls(
    client,
    test_user,
    test_project,
    test_target,
):
    _authorize(client, test_user)

    response = await client.get(f"/api/projects/{test_project.id}/targets")

    assert response.status_code == 200
    target_item = next(
        item for item in response.json()["items"] if item["id"] == test_target.id
    )
    assert target_item[FIELD_NAME] == 0


@pytest.mark.asyncio
async def test_targets_list_sums_pt_spent_for_target(
    client,
    db_session,
    test_user,
    test_project,
    test_target,
    test_gacha_prize,
):
    await _create_roll(
        db_session,
        test_gacha_prize.gacha_set_id,
        test_gacha_prize.id,
        test_target.id,
        roll_number=1,
        pt_spent=2,
    )
    await _create_roll(
        db_session,
        test_gacha_prize.gacha_set_id,
        test_gacha_prize.id,
        test_target.id,
        roll_number=2,
        pt_spent=5,
    )
    _authorize(client, test_user)

    response = await client.get(f"/api/projects/{test_project.id}/targets")

    assert response.status_code == 200
    target_item = next(
        item for item in response.json()["items"] if item["id"] == test_target.id
    )
    assert target_item[FIELD_NAME] == 7


@pytest.mark.asyncio
async def test_targets_list_keeps_total_pt_spent_independent_by_target(
    client,
    db_session,
    test_user,
    test_project,
    test_target,
    test_target2,
    test_gacha_prize,
):
    await _create_roll(
        db_session,
        test_gacha_prize.gacha_set_id,
        test_gacha_prize.id,
        test_target.id,
        roll_number=1,
        pt_spent=3,
    )
    await _create_roll(
        db_session,
        test_gacha_prize.gacha_set_id,
        test_gacha_prize.id,
        test_target2.id,
        roll_number=1,
        pt_spent=11,
    )
    _authorize(client, test_user)

    response = await client.get(f"/api/projects/{test_project.id}/targets")

    assert response.status_code == 200
    items = {item["id"]: item for item in response.json()["items"]}
    assert items[test_target.id][FIELD_NAME] == 3
    assert items[test_target2.id][FIELD_NAME] == 11


@pytest.mark.asyncio
async def test_targets_list_free_rolls_do_not_add_total_pt_spent(
    client,
    db_session,
    test_user,
    test_project,
    test_target,
    test_gacha_set,
    test_gacha_prize,
):
    test_gacha_set.pt_per_roll = 10
    await db_session.commit()
    await _create_roll(
        db_session,
        test_gacha_set.id,
        test_gacha_prize.id,
        test_target.id,
        roll_number=1,
        pt_spent=0,
        is_free_draw=True,
    )
    _authorize(client, test_user)

    response = await client.get(f"/api/projects/{test_project.id}/targets")

    assert response.status_code == 200
    target_item = next(
        item for item in response.json()["items"] if item["id"] == test_target.id
    )
    assert target_item[FIELD_NAME] == 0


@pytest.mark.asyncio
async def test_targets_list_with_archived_includes_archived_total_pt_spent(
    client,
    db_session,
    test_user,
    test_project,
    test_archived_target,
    test_gacha_prize,
):
    await _create_roll(
        db_session,
        test_gacha_prize.gacha_set_id,
        test_gacha_prize.id,
        test_archived_target.id,
        roll_number=1,
        pt_spent=4,
    )
    _authorize(client, test_user)

    response = await client.get(
        f"/api/projects/{test_project.id}/targets",
        params={"include_archived": True},
    )

    assert response.status_code == 200
    target_item = next(
        item
        for item in response.json()["items"]
        if item["id"] == test_archived_target.id
    )
    assert target_item[FIELD_NAME] == 4


@pytest.mark.asyncio
async def test_targets_list_rejects_non_owner_without_total_pt_spent(
    client,
    test_other_user,
    test_project,
):
    _authorize(client, test_other_user)

    response = await client.get(f"/api/projects/{test_project.id}/targets")

    assert response.status_code == 403
    assert FIELD_NAME not in response.json()


@pytest.mark.asyncio
async def test_targets_list_preserves_existing_fields_with_total_pt_spent(
    client,
    test_user,
    test_project,
    test_target,
):
    _authorize(client, test_user)

    response = await client.get(f"/api/projects/{test_project.id}/targets")

    assert response.status_code == 200
    data = response.json()
    assert data["total"] == 1
    target_item = data["items"][0]
    assert target_item["id"] == test_target.id
    assert target_item["project_id"] == test_project.id
    assert target_item["name"] == test_target.name
    assert target_item["dl_token"] == test_target.dl_token
    assert target_item["is_archived"] is False
    assert target_item["prize_count"] == 0
    assert target_item["file_count"] == 0
    assert FIELD_NAME in target_item


@pytest.mark.asyncio
async def test_targets_list_query_count_does_not_grow_with_target_count(
    client,
    db_session,
    test_user,
    test_project,
    test_target,
    test_target2,
    test_archived_target,
    test_gacha_prize,
):
    for target in (test_target, test_target2):
        await _create_roll(
            db_session,
            test_gacha_prize.gacha_set_id,
            test_gacha_prize.id,
            target.id,
            roll_number=1,
            pt_spent=1,
        )
    _authorize(client, test_user)

    original_execute = db_session.execute
    execute_count = 0

    async def counting_execute(*args, **kwargs):
        nonlocal execute_count
        execute_count += 1
        return await original_execute(*args, **kwargs)

    db_session.execute = counting_execute
    first_response = await client.get(f"/api/projects/{test_project.id}/targets")
    first_count = execute_count
    execute_count = 0

    db_session.add(
        Target(
            project_id=test_project.id,
            name="Viewer3",
            dl_token="example-target-token",
            is_archived=False,
        )
    )
    await db_session.commit()

    second_response = await client.get(f"/api/projects/{test_project.id}/targets")

    assert first_response.status_code == 200
    assert second_response.status_code == 200
    assert execute_count == first_count
