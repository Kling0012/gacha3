import pytest
from datetime import datetime, timezone
from httpx import AsyncClient
from sqlalchemy import event, text
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.gacha import GachaPrize, GachaSet
from app.models.project import Project
from app.models.target import Target
from app.models.user import User


def _target(project_id: int, name: str, ordinal: int, *, archived: bool = False) -> Target:
    return Target(
        project_id=project_id,
        name=name,
        dl_token=f"example-target-token-{project_id}-{name}",
        is_archived=archived,
        created_at=datetime(2026, 1, ordinal, tzinfo=timezone.utc),
    )


async def _add_spent_roll(
    db_session: AsyncSession,
    project: Project,
    target: Target,
    roll_number: int,
    pt_spent: int,
) -> None:
    gacha_set = GachaSet(project_id=project.id, name=f"Gacha {target.name} {roll_number}")
    db_session.add(gacha_set)
    await db_session.flush()

    prize = GachaPrize(
        gacha_set_id=gacha_set.id,
        name=f"Prize {target.name} {roll_number}",
        weight=1,
        is_lose=False,
        point_value=pt_spent,
    )
    db_session.add(prize)
    await db_session.flush()

    columns = await db_session.execute(text("PRAGMA table_info(gacha_rolls)"))
    if "pt_spent" not in {row[1] for row in columns.fetchall()}:
        return

    await db_session.execute(
        text(
            """
            INSERT INTO gacha_rolls
                (gacha_set_id, target_id, gacha_prize_id, roll_number, is_pity,
                 is_free_draw, pt_spent)
            VALUES
                (:gacha_set_id, :target_id, :gacha_prize_id, :roll_number, 0, 0,
                 :pt_spent)
            """
        ),
        {
            "gacha_set_id": gacha_set.id,
            "target_id": target.id,
            "gacha_prize_id": prize.id,
            "roll_number": roll_number,
            "pt_spent": pt_spent,
        },
    )


async def _list_targets(
    client: AsyncClient,
    token: str,
    project: Project,
    *,
    include_archived: bool = False,
) -> dict:
    response = await client.get(
        f"/api/projects/{project.id}/targets",
        params={"include_archived": include_archived},
        headers={"Authorization": f"Bearer {token}"},
    )

    assert response.status_code == 200
    return response.json()


@pytest.mark.asyncio
async def test_target_list_total_pt_spent_sums_each_targets_project_draws(
    client: AsyncClient,
    db_session: AsyncSession,
    test_user: User,
    test_user_token: str,
    test_project: Project,
):
    first = _target(test_project.id, "first", 1)
    second = _target(test_project.id, "second", 2)
    other_project = Project(
        name="Other project",
        created_by=test_user.id,
        is_public=True,
        allow_search=True,
        status="active",
    )
    other_target = _target(0, "other", 3)
    db_session.add_all([first, second, other_project])
    await db_session.flush()
    other_target.project_id = other_project.id
    db_session.add(other_target)
    await db_session.flush()

    await _add_spent_roll(db_session, test_project, first, 1, 3)
    await _add_spent_roll(db_session, test_project, first, 2, 4)
    await _add_spent_roll(db_session, other_project, other_target, 1, 100)
    await db_session.commit()

    data = await _list_targets(client, test_user_token, test_project)
    totals = {item["name"]: item["total_pt_spent"] for item in data["items"]}

    assert totals == {"first": 7, "second": 0}


@pytest.mark.asyncio
async def test_target_list_total_pt_spent_defaults_to_zero_without_draws(
    client: AsyncClient,
    db_session: AsyncSession,
    test_user_token: str,
    test_project: Project,
):
    db_session.add(_target(test_project.id, "listener", 1))
    await db_session.commit()

    data = await _list_targets(client, test_user_token, test_project)

    assert data["items"][0]["total_pt_spent"] == 0


@pytest.mark.asyncio
async def test_target_list_preserves_fields_and_creation_order(
    client: AsyncClient,
    db_session: AsyncSession,
    test_user_token: str,
    test_project: Project,
):
    first = _target(test_project.id, "first", 1)
    second = _target(test_project.id, "second", 2)
    db_session.add_all([first, second])
    await db_session.commit()

    data = await _list_targets(client, test_user_token, test_project)

    assert [item["name"] for item in data["items"]] == ["first", "second"]
    assert [item["id"] for item in data["items"]] == [first.id, second.id]
    assert [item["project_id"] for item in data["items"]] == [
        test_project.id,
        test_project.id,
    ]
    assert [item["dl_token"] for item in data["items"]] == [
        first.dl_token,
        second.dl_token,
    ]
    assert [item["dl_url"] for item in data["items"]] == [
        f"/dl/{first.dl_token}",
        f"/dl/{second.dl_token}",
    ]
    assert [item["is_archived"] for item in data["items"]] == [False, False]
    assert [item["archived_at"] for item in data["items"]] == [None, None]
    assert [item["archived_name"] for item in data["items"]] == [None, None]
    assert [item["created_at"] for item in data["items"]] == [
        "2026-01-01T00:00:00Z",
        "2026-01-02T00:00:00Z",
    ]
    assert [item["updated_at"] for item in data["items"]] == [None, None]
    assert [item["prize_count"] for item in data["items"]] == [0, 0]
    assert [item["file_count"] for item in data["items"]] == [0, 0]
    assert data["total"] == 2


@pytest.mark.asyncio
async def test_target_list_total_pt_spent_avoids_per_target_queries(
    client: AsyncClient,
    db_session: AsyncSession,
    test_user_token: str,
    test_project: Project,
):
    first = _target(test_project.id, "first", 1)
    db_session.add(first)
    await db_session.flush()
    await db_session.commit()

    queries = []

    def record_query(conn, cursor, statement, parameters, context, executemany):
        queries.append(statement)

    event.listen(db_session.bind.sync_engine, "before_cursor_execute", record_query)
    try:
        queries.clear()
        baseline_response = await client.get(
            f"/api/projects/{test_project.id}/targets",
            headers={"Authorization": f"Bearer {test_user_token}"},
        )
        baseline_count = len(queries)
        assert baseline_response.status_code == 200

        second = _target(test_project.id, "second", 2)
        third = _target(test_project.id, "third", 3)
        fourth = _target(test_project.id, "fourth", 4)
        db_session.add_all([second, third, fourth])
        await db_session.flush()
        await _add_spent_roll(db_session, test_project, second, 1, 2)
        await _add_spent_roll(db_session, test_project, third, 1, 5)
        await _add_spent_roll(db_session, test_project, fourth, 1, 7)
        await db_session.commit()

        queries.clear()
        expanded_response = await client.get(
            f"/api/projects/{test_project.id}/targets",
            headers={"Authorization": f"Bearer {test_user_token}"},
        )
        expanded_count = len(queries)
        assert expanded_response.status_code == 200
    finally:
        event.remove(db_session.bind.sync_engine, "before_cursor_execute", record_query)

    assert expanded_count <= baseline_count + 1
