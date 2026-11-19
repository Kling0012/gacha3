import pytest

from app.models.gacha import GachaPrize, GachaRoll, GachaSet
from app.models.target import Target
from app.services import target as target_service


def _url(project_id: int) -> str:
    return f"/api/projects/{project_id}/targets"


def _aggregation_function():
    aggregate = getattr(target_service, "get_project_targets_total_pt_spent", None)
    if aggregate is None:
        pytest.fail("get_project_targets_total_pt_spent is not implemented")
    return aggregate


async def test_targets_list_without_rolls_reports_zero_total_pt_spent(
    client,
    test_user_token,
    test_project,
    test_target,
):
    response = await client.get(
        _url(test_project.id),
        headers={"Authorization": f"Bearer {test_user_token}"},
    )

    assert response.status_code == 200
    target_item = next(
        item for item in response.json()["items"] if item["id"] == test_target.id
    )
    assert target_item["total_pt_spent"] == 0


async def test_targets_list_sums_pt_spent_across_rolls_for_each_target(
    client,
    test_user_token,
    test_project,
    test_gacha_set_with_prizes,
    test_target,
    test_target2,
):
    roll_responses = [
        await client.post(
            f"/api/projects/{test_project.id}/gacha-sets/{test_gacha_set_with_prizes.id}/roll",
            json={"target_id": test_target.id, "pt": 2},
            headers={"Authorization": f"Bearer {test_user_token}"},
        ),
        await client.post(
            f"/api/projects/{test_project.id}/gacha-sets/{test_gacha_set_with_prizes.id}/roll",
            json={"target_id": test_target2.id, "pt": 3},
            headers={"Authorization": f"Bearer {test_user_token}"},
        ),
    ]
    assert all(response.status_code == 200 for response in roll_responses)

    response = await client.get(
        _url(test_project.id),
        headers={"Authorization": f"Bearer {test_user_token}"},
    )

    assert response.status_code == 200
    items = {item["id"]: item["total_pt_spent"] for item in response.json()["items"]}
    assert items == {test_target.id: 2, test_target2.id: 3}


async def test_target_pt_spent_aggregation_uses_one_query_for_all_targets(
    db_session,
    test_project,
):
    aggregate = _aggregation_function()
    executed_queries = []

    class RecordingSession:
        async def execute(self, *args, **kwargs):
            if args:
                executed_queries.append(args[0])
            return await db_session.execute(*args, **kwargs)

    totals = await aggregate(RecordingSession(), test_project.id)

    assert totals == {}
    assert len(executed_queries) == 1


async def test_target_pt_spent_aggregation_excludes_other_projects(
    db_session,
    test_project,
    test_gacha_set_with_prizes,
    test_target,
    test_other_project,
    test_other_user,
):
    aggregate = _aggregation_function()
    prize = test_gacha_set_with_prizes.prizes[0]
    db_session.add(
        GachaRoll(
            gacha_set_id=test_gacha_set_with_prizes.id,
            target_id=test_target.id,
            gacha_prize_id=prize.id,
            roll_number=1,
            pt_spent=7,
        )
    )

    other_target = Target(
        project_id=test_other_project.id,
        name="Other Project Viewer",
        dl_token="example-token",
    )
    other_gacha_set = GachaSet(
        project_id=test_other_project.id,
        name="Other Project Gacha",
    )
    db_session.add(other_target)
    db_session.add(other_gacha_set)
    await db_session.flush()

    other_prize = GachaPrize(
        gacha_set_id=other_gacha_set.id,
        name="Other Project Prize",
        weight=1,
    )
    db_session.add(other_prize)
    await db_session.flush()
    db_session.add(
        GachaRoll(
            gacha_set_id=other_gacha_set.id,
            target_id=other_target.id,
            gacha_prize_id=other_prize.id,
            roll_number=1,
            pt_spent=99,
        )
    )
    await db_session.commit()

    totals = await aggregate(db_session, test_project.id)

    assert totals == {test_target.id: 7}


async def test_targets_list_preserves_existing_response_fields(
    client,
    test_user_token,
    test_project,
    test_target,
):
    response = await client.get(
        _url(test_project.id),
        headers={"Authorization": f"Bearer {test_user_token}"},
    )

    assert response.status_code == 200
    data = response.json()
    assert data["total"] == 1
    assert {
        "id",
        "project_id",
        "name",
        "dl_token",
        "dl_url",
        "is_archived",
        "archived_at",
        "archived_name",
        "receive_last_opened_at",
        "created_at",
        "updated_at",
        "prize_count",
        "file_count",
    }.issubset(data["items"][0])


async def test_targets_list_rejects_non_owner(
    client,
    test_other_user_token,
    test_project,
):
    response = await client.get(
        _url(test_project.id),
        headers={"Authorization": f"Bearer {test_other_user_token}"},
    )

    assert response.status_code == 403


async def test_targets_list_rejects_unauthenticated_request(
    client,
    test_project,
):
    response = await client.get(_url(test_project.id))

    assert response.status_code == 401
