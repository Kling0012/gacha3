"""Project targets listing: total_pt_spent per listener.

``GET /api/projects/{pid}/targets`` must expose the sum of the listener's
``gacha_rolls.pt_spent`` in that project as ``total_pt_spent`` (0 when the
listener has no rolls), without changing the rest of the listing or turning
the aggregate into an N+1 lookup.
"""

from datetime import datetime, timezone

from sqlalchemy import event

from app.models.gacha import (
    DrawMode,
    GachaPrize,
    GachaRoll,
    GachaSet,
    GachaSetStatus,
)
from app.models.target import Target


LIST_PATH = "/api/projects/{project_id}/targets"


def _auth(token: str) -> dict:
    return {"Authorization": f"Bearer {token}"}


def _items_by_id(payload: dict) -> dict:
    return {item["id"]: item for item in payload["items"]}


async def _create_gacha_with_prize(db_session, project_id: int, name: str):
    gacha_set = GachaSet(
        project_id=project_id,
        name=name,
        draw_mode=DrawMode.REPEATABLE.value,
        status=GachaSetStatus.ACTIVE.value,
    )
    db_session.add(gacha_set)
    await db_session.flush()

    prize = GachaPrize(
        gacha_set_id=gacha_set.id,
        name=f"{name}-prize",
        weight=1,
        is_lose=False,
    )
    db_session.add(prize)
    await db_session.flush()
    return gacha_set, prize


async def _add_roll(
    db_session,
    gacha_set: GachaSet,
    prize: GachaPrize,
    target: Target,
    *,
    pt_spent: int,
    roll_number: int = 1,
    is_comp: bool = False,
) -> GachaRoll:
    roll = GachaRoll(
        gacha_set_id=gacha_set.id,
        target_id=target.id,
        gacha_prize_id=prize.id,
        roll_number=roll_number,
        is_comp=is_comp,
        pt_spent=pt_spent,
    )
    db_session.add(roll)
    await db_session.flush()
    return roll


async def _create_target(
    db_session,
    project_id: int,
    name: str,
    *,
    created_at: datetime,
    is_archived: bool = False,
) -> Target:
    target = Target(
        project_id=project_id,
        name=name,
        dl_token=f"example-token-{name}",
        is_archived=is_archived,
        created_at=created_at,
    )
    db_session.add(target)
    await db_session.flush()
    return target


async def test_list_targets_with_pt_3300_and_comp_10000_returns_total_pt_spent_13300(
    client,
    db_session,
    test_user_token,
    test_project,
    test_target,
):
    gacha_set, prize = await _create_gacha_with_prize(
        db_session, test_project.id, "example-gacha-total"
    )
    await _add_roll(
        db_session, gacha_set, prize, test_target,
        pt_spent=3300, roll_number=1,
    )
    await _add_roll(
        db_session, gacha_set, prize, test_target,
        pt_spent=10000, roll_number=2, is_comp=True,
    )
    await db_session.commit()

    response = await client.get(
        LIST_PATH.format(project_id=test_project.id),
        headers=_auth(test_user_token),
    )

    assert response.status_code == 200
    item = _items_by_id(response.json())[test_target.id]
    assert "total_pt_spent" in item
    assert item["total_pt_spent"] == 13300


async def test_list_targets_without_rolls_returns_total_pt_spent_zero(
    client,
    db_session,
    test_user_token,
    test_project,
    test_target,
):
    gacha_set, prize = await _create_gacha_with_prize(
        db_session, test_project.id, "example-gacha-unrolled"
    )
    rolled_target = await _create_target(
        db_session,
        test_project.id,
        "example-rolled-listener",
        created_at=datetime(2030, 1, 1, tzinfo=timezone.utc),
    )
    await _add_roll(
        db_session, gacha_set, prize, rolled_target,
        pt_spent=13300, roll_number=1,
    )
    await db_session.commit()

    response = await client.get(
        LIST_PATH.format(project_id=test_project.id),
        headers=_auth(test_user_token),
    )

    assert response.status_code == 200
    item = _items_by_id(response.json())[test_target.id]
    assert "total_pt_spent" in item
    assert item["total_pt_spent"] == 0


async def test_list_targets_keeps_existing_target_fields_unchanged(
    client,
    test_user_token,
    test_project,
    test_target,
):
    response = await client.get(
        LIST_PATH.format(project_id=test_project.id),
        headers=_auth(test_user_token),
    )

    assert response.status_code == 200
    item = _items_by_id(response.json())[test_target.id]
    assert item["project_id"] == test_project.id
    assert item["name"] == test_target.name
    assert item["dl_token"] == test_target.dl_token
    assert item["dl_url"] == f"/dl/{test_target.dl_token}"
    assert item["is_archived"] is False
    assert item["archived_at"] is None
    assert item["archived_name"] is None
    assert item["receive_last_opened_at"] is None
    assert item["prize_count"] == 0
    assert item["file_count"] == 0


async def test_list_targets_keeps_active_target_order_and_total(
    client,
    db_session,
    test_user_token,
    test_project,
):
    await _create_target(
        db_session,
        test_project.id,
        "example-first",
        created_at=datetime(2030, 1, 1, tzinfo=timezone.utc),
    )
    await _create_target(
        db_session,
        test_project.id,
        "example-second",
        created_at=datetime(2030, 1, 2, tzinfo=timezone.utc),
    )
    await _create_target(
        db_session,
        test_project.id,
        "example-archived",
        created_at=datetime(2030, 1, 3, tzinfo=timezone.utc),
        is_archived=True,
    )
    await db_session.commit()

    response = await client.get(
        LIST_PATH.format(project_id=test_project.id),
        headers=_auth(test_user_token),
    )

    assert response.status_code == 200
    data = response.json()
    assert data["total"] == 2
    assert [item["name"] for item in data["items"]] == [
        "example-first",
        "example-second",
    ]


async def test_list_targets_computes_total_pt_spent_per_target(
    client,
    db_session,
    test_user_token,
    test_project,
    test_target,
):
    gacha_set, prize = await _create_gacha_with_prize(
        db_session, test_project.id, "example-gacha-per-target"
    )
    other_target = await _create_target(
        db_session,
        test_project.id,
        "example-other-listener",
        created_at=datetime(2030, 1, 1, tzinfo=timezone.utc),
    )
    await _add_roll(
        db_session, gacha_set, prize, test_target,
        pt_spent=3300, roll_number=1,
    )
    await _add_roll(
        db_session, gacha_set, prize, other_target,
        pt_spent=200, roll_number=1,
    )
    await db_session.commit()

    response = await client.get(
        LIST_PATH.format(project_id=test_project.id),
        headers=_auth(test_user_token),
    )

    assert response.status_code == 200
    items = _items_by_id(response.json())
    assert items[test_target.id]["total_pt_spent"] == 3300
    assert items[other_target.id]["total_pt_spent"] == 200


async def test_list_targets_sums_total_pt_spent_across_gacha_sets_in_project(
    client,
    db_session,
    test_user_token,
    test_project,
    test_target,
):
    first_set, first_prize = await _create_gacha_with_prize(
        db_session, test_project.id, "example-gacha-set-first"
    )
    second_set, second_prize = await _create_gacha_with_prize(
        db_session, test_project.id, "example-gacha-set-second"
    )
    await _add_roll(
        db_session, first_set, first_prize, test_target,
        pt_spent=1200, roll_number=1,
    )
    await _add_roll(
        db_session, second_set, second_prize, test_target,
        pt_spent=800, roll_number=1,
    )
    await db_session.commit()

    response = await client.get(
        LIST_PATH.format(project_id=test_project.id),
        headers=_auth(test_user_token),
    )

    assert response.status_code == 200
    item = _items_by_id(response.json())[test_target.id]
    assert item["total_pt_spent"] == 2000


async def test_list_targets_uses_one_aggregate_query_for_total_pt_spent(
    client,
    db_session,
    test_user_token,
    test_project,
    test_target,
):
    gacha_set, prize = await _create_gacha_with_prize(
        db_session, test_project.id, "example-gacha-query-count"
    )
    targets = [test_target]
    for index in range(2):
        targets.append(
            await _create_target(
                db_session,
                test_project.id,
                f"example-query-target-{index}",
                created_at=datetime(2030, 1, 1, index, tzinfo=timezone.utc),
            )
        )
    for index, target in enumerate(targets):
        await _add_roll(
            db_session, gacha_set, prize, target,
            pt_spent=(index + 1) * 100, roll_number=1,
        )
    await db_session.commit()

    statements = []

    def _capture(conn, cursor, statement, parameters, context, executemany):
        statements.append(statement)

    engine = db_session.get_bind()
    event.listen(engine, "before_cursor_execute", _capture)
    try:
        response = await client.get(
            LIST_PATH.format(project_id=test_project.id),
            headers=_auth(test_user_token),
        )
    finally:
        event.remove(engine, "before_cursor_execute", _capture)

    assert response.status_code == 200
    aggregate_statements = [
        statement
        for statement in statements
        if "gacha_rolls" in statement.lower()
        and "pt_spent" in statement.lower()
        and "sum(" in statement.lower()
    ]
    assert len(aggregate_statements) == 1


async def test_list_targets_rejects_non_owner_regardless_of_total_pt_spent(
    client,
    test_other_user_token,
    test_project,
):
    response = await client.get(
        LIST_PATH.format(project_id=test_project.id),
        headers=_auth(test_other_user_token),
    )

    assert response.status_code == 403
