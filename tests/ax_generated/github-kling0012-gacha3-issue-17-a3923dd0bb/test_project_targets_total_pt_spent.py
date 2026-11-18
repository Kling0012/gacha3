from sqlalchemy.ext.asyncio import AsyncSession

from app.models.gacha import GachaPrize, GachaRoll, GachaSet
from app.models.project import Project
from app.models.target import Target


async def _create_target(
    db_session: AsyncSession,
    project: Project,
    name: str,
    token: str,
) -> Target:
    target = Target(
        project_id=project.id,
        name=name,
        dl_token=token,
    )
    db_session.add(target)
    await db_session.commit()
    await db_session.refresh(target)
    return target


async def _create_prize(db_session: AsyncSession, project: Project) -> GachaPrize:
    gacha_set = GachaSet(project_id=project.id, name="Points Set")
    db_session.add(gacha_set)
    await db_session.flush()

    prize = GachaPrize(
        gacha_set_id=gacha_set.id,
        name="Example Prize",
        weight=1,
    )
    db_session.add(prize)
    await db_session.commit()
    await db_session.refresh(prize)
    return prize


async def _add_roll(
    db_session: AsyncSession,
    prize: GachaPrize,
    target: Target,
    roll_number: int,
    pt_spent: int,
) -> None:
    db_session.add(
        GachaRoll(
            gacha_set_id=prize.gacha_set_id,
            target_id=target.id,
            gacha_prize_id=prize.id,
            roll_number=roll_number,
            pt_spent=pt_spent,
        )
    )
    await db_session.commit()


async def _list_targets(client, token: str, project_id: int) -> dict:
    response = await client.get(
        f"/api/projects/{project_id}/targets",
        headers={"Authorization": f"Bearer {token}"},
    )
    assert response.status_code == 200
    return response.json()


async def test_list_targets_returns_total_pt_spent_summed_for_each_target(
    client,
    db_session: AsyncSession,
    test_user_token: str,
    test_project: Project,
    test_target: Target,
    test_target2: Target,
):
    prize = await _create_prize(db_session, test_project)
    await _add_roll(db_session, prize, test_target, 1, 10)
    await _add_roll(db_session, prize, test_target, 2, 0)
    await _add_roll(db_session, prize, test_target2, 1, 7)

    data = await _list_targets(client, test_user_token, test_project.id)
    totals = {item["name"]: item["total_pt_spent"] for item in data["items"]}

    assert totals == {"Viewer1": 15, "Viewer2": 7}


async def test_list_targets_returns_zero_total_pt_spent_for_target_without_rolls(
    client,
    test_user_token: str,
    test_project: Project,
    test_target: Target,
):
    data = await _list_targets(client, test_user_token, test_project.id)

    assert data["items"][0]["total_pt_spent"] == 0


async def test_list_targets_excludes_other_project_rolls_from_total_pt_spent(
    client,
    db_session: AsyncSession,
    test_user_token: str,
    test_project: Project,
    test_other_project: Project,
    test_target: Target,
):
    project_prize = await _create_prize(db_session, test_project)
    other_target = await _create_target(
        db_session,
        test_other_project,
        "OtherProjectViewer",
        "example-other-project-viewer-token",
    )
    other_prize = await _create_prize(db_session, test_other_project)
    await _add_roll(db_session, project_prize, test_target, 1, 3)
    await _add_roll(db_session, other_prize, other_target, 1, 1002)

    data = await _list_targets(client, test_user_token, test_project.id)

    assert data["items"] == [
        {
            "id": test_target.id,
            "project_id": test_project.id,
            "name": test_target.name,
            "dl_token": test_target.dl_token,
            "dl_url": f"/dl/{test_target.dl_token}",
            "is_archived": False,
            "archived_at": None,
            "archived_name": None,
            "created_at": test_target.created_at.isoformat(),
            "updated_at": None,
            "prize_count": 1,
            "file_count": 0,
            "total_pt_spent": 3,
        }
    ]


async def test_list_targets_preserves_existing_fields_when_adding_total_pt_spent(
    client,
    test_user_token: str,
    test_project: Project,
    test_target: Target,
):
    data = await _list_targets(client, test_user_token, test_project.id)

    assert set(data["items"][0]) == {
        "id",
        "project_id",
        "name",
        "dl_token",
        "dl_url",
        "is_archived",
        "archived_at",
        "archived_name",
        "created_at",
        "updated_at",
        "prize_count",
        "file_count",
        "total_pt_spent",
    }


async def test_list_targets_adds_total_pt_spent_without_per_target_aggregation_queries(
    client,
    db_session: AsyncSession,
    monkeypatch,
    test_user_token: str,
    test_project: Project,
    test_target: Target,
):
    prize = await _create_prize(db_session, test_project)
    await _add_roll(db_session, prize, test_target, 1, 11)
    execute_count = 0
    original_execute = db_session.execute

    async def count_execute(*args, **kwargs):
        nonlocal execute_count
        execute_count += 1
        return await original_execute(*args, **kwargs)

    monkeypatch.setattr(db_session, "execute", count_execute)

    one_target_data = await _list_targets(client, test_user_token, test_project.id)
    one_target_execute_count = execute_count

    await _create_target(db_session, test_project, "ViewerB", "example-viewer-b-token")
    await _create_target(db_session, test_project, "ViewerC", "example-viewer-c-token")
    three_targets_data = await _list_targets(client, test_user_token, test_project.id)

    assert one_target_data["total"] == 1
    assert three_targets_data["total"] == 3
    assert {
        item["name"]: item["total_pt_spent"]
        for item in three_targets_data["items"]
    } == {"Viewer1": 11, "ViewerB": 0, "ViewerC": 0}
    assert execute_count - one_target_execute_count <= 1


async def test_target_list_change_keeps_download_page_endpoint_usable(
    client,
    test_target: Target,
):
    response = await client.get(f"/api/dl/{test_target.dl_token}")

    assert response.status_code == 200
    assert response.json()["target_name"] == test_target.name
