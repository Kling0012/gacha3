"""Contract for the complete-set draw option (コンプリート引き) of the roll API.

Endpoints under test (existing ones, no new route):
- POST /api/projects/{project_id}/gacha-sets/{gacha_set_id}/roll
- POST /api/projects/{project_id}/gacha-sets/{gacha_set_id}/test-roll

Contract
--------
Request
    ``GachaRollRequest`` gains ``is_complete_draw: bool = False``.
    It is mutually exclusive with ``count`` and ``pt``; sending either together
    with ``is_complete_draw=true`` is a validation error (HTTP 422).

Selection
    A complete draw emits every *winning* prize (``is_lose == False``) of the
    active gacha set that can still be drawn, one prize at a time:
    - one entry in ``results`` and one ``GachaRoll`` row per prize,
    - prizes whose file has ``stock_quantity == 0`` are skipped and reported in
      ``stock_out_prize_names``,
    - in exhaustible modes prizes that are already drawn are skipped,
    - lose prizes are never emitted,
    - each emitted prize with finite stock consumes exactly one unit.

Record keeping
    ``GachaRoll`` records the draw type in ``draw_type``: ``"complete"`` for
    complete draws, any non-``"complete"`` label for ordinary count/pt draws.
    Won files are added to the target distribution as usual.
    The test-roll endpoint honours the option without persisting anything.

Nothing else about the existing roll behaviour changes.
"""
import pytest
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.distribution import Distribution
from app.models.file import File
from app.models.gacha import GachaPrize, GachaRoll, GachaSet, GachaSetStatus
from app.models.project import Project
from app.models.target import Target
from app.models.user import User


ROLL_PATH = "/api/projects/{project_id}/gacha-sets/{gacha_set_id}/roll"
TEST_ROLL_PATH = "/api/projects/{project_id}/gacha-sets/{gacha_set_id}/test-roll"
COMPLETE_DRAW_FIELD = "is_complete_draw"


def _headers(token: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {token}"}


async def _add_file(
    db_session: AsyncSession,
    project: Project,
    uploader: User,
    name: str,
    stock_quantity: int | None,
) -> File:
    file = File(
        project_id=project.id,
        filename=f"{name}.bin",
        original_name=f"{name}.bin",
        file_path=f"/tmp/{name}.bin",
        file_size=1024,
        mime_type="application/octet-stream",
        uploaded_by=uploader.id,
        stock_quantity=stock_quantity,
    )
    db_session.add(file)
    await db_session.flush()
    return file


async def _build_active_set(
    db_session: AsyncSession,
    project: Project,
    uploader: User,
    *,
    draw_mode: str = "repeatable",
    winning_stock: list[int | None] | None = None,
    with_lose_prize: bool = True,
    name: str = "example-complete-set",
) -> tuple[GachaSet, list[tuple[GachaPrize, File]]]:
    """Create an active gacha set with one file per winning prize.

    ``winning_stock`` gives the stock quantity of each winning prize file
    (``None`` = unlimited). Returns the set and ``[(prize, file), ...]``.
    """
    stock_values = [None, None, None] if winning_stock is None else winning_stock
    gacha_set = GachaSet(
        project_id=project.id,
        name=name,
        description="example set for complete draw",
        draw_mode=draw_mode,
        probability_mode="weight",
        status=GachaSetStatus.ACTIVE.value,
    )
    db_session.add(gacha_set)
    await db_session.flush()

    prizes: list[tuple[GachaPrize, File]] = []
    for index, stock_quantity in enumerate(stock_values, start=1):
        file = await _add_file(
            db_session,
            project,
            uploader,
            f"example-prize-{index}",
            stock_quantity,
        )
        prize = GachaPrize(
            gacha_set_id=gacha_set.id,
            file_id=file.id,
            name=f"example-prize-{index}",
            description="example winning prize",
            weight=1,
            is_lose=False,
        )
        db_session.add(prize)
        prizes.append((prize, file))

    if with_lose_prize:
        db_session.add(
            GachaPrize(
                gacha_set_id=gacha_set.id,
                file_id=None,
                name="example-lose",
                description="example lose prize",
                weight=900,
                is_lose=True,
                lose_message="残念！次回に期待！",
            )
        )

    await db_session.commit()
    await db_session.refresh(gacha_set)
    return gacha_set, prizes


async def _post_complete_draw(
    client,
    token: str,
    project_id: int,
    gacha_set_id: int,
    target_id: int,
    *,
    test_mode: bool = False,
):
    path = (TEST_ROLL_PATH if test_mode else ROLL_PATH).format(
        project_id=project_id, gacha_set_id=gacha_set_id
    )
    return await client.post(
        path,
        json={"target_id": target_id, COMPLETE_DRAW_FIELD: True},
        headers=_headers(token),
    )


def _draw_type(roll: GachaRoll) -> str:
    """Read the recorded draw type, failing while the field is not implemented."""
    value = getattr(roll, "draw_type", None)
    if value is None:
        pytest.fail("GachaRoll.draw_type is not implemented")
    return value


async def _recorded_rolls(
    db_session: AsyncSession, gacha_set_id: int, target_id: int
) -> list[GachaRoll]:
    result = await db_session.execute(
        select(GachaRoll)
        .where(
            GachaRoll.gacha_set_id == gacha_set_id,
            GachaRoll.target_id == target_id,
        )
        .order_by(GachaRoll.roll_number)
    )
    return list(result.scalars())


async def test_roll_complete_draw_emits_every_winning_prize_once(
    client,
    test_user_token,
    test_user,
    test_project,
    test_target,
    db_session,
):
    gacha_set, prizes = await _build_active_set(db_session, test_project, test_user)

    response = await _post_complete_draw(
        client, test_user_token, test_project.id, gacha_set.id, test_target.id
    )

    assert response.status_code == 200
    data = response.json()
    assert data["total_rolls"] == 3
    assert len(data["results"]) == 3
    assert sorted(item["prize_name"] for item in data["results"]) == [
        "example-prize-1",
        "example-prize-2",
        "example-prize-3",
    ]
    assert sorted(item["prize_id"] for item in data["results"]) == sorted(
        prize.id for prize, _ in prizes
    )


async def test_roll_complete_draw_never_emits_lose_prize(
    client,
    test_user_token,
    test_user,
    test_project,
    test_target,
    db_session,
):
    gacha_set, _ = await _build_active_set(db_session, test_project, test_user)

    response = await _post_complete_draw(
        client, test_user_token, test_project.id, gacha_set.id, test_target.id
    )

    assert response.status_code == 200
    results = response.json()["results"]
    assert [item["is_lose"] for item in results] == [False] * len(results)
    assert "example-lose" not in [item["prize_name"] for item in results]


async def test_roll_complete_draw_skips_prize_without_stock(
    client,
    test_user_token,
    test_user,
    test_project,
    test_target,
    db_session,
):
    gacha_set, _ = await _build_active_set(
        db_session, test_project, test_user, winning_stock=[None, 0, None]
    )

    response = await _post_complete_draw(
        client, test_user_token, test_project.id, gacha_set.id, test_target.id
    )

    assert response.status_code == 200
    data = response.json()
    assert sorted(item["prize_name"] for item in data["results"]) == [
        "example-prize-1",
        "example-prize-3",
    ]
    assert "example-prize-2" in data["stock_out_prize_names"]


async def test_roll_complete_draw_consumes_one_stock_per_emitted_prize(
    client,
    test_user_token,
    test_user,
    test_project,
    test_target,
    db_session,
):
    gacha_set, prizes = await _build_active_set(
        db_session, test_project, test_user, winning_stock=[2, None]
    )
    limited_prize, limited_file = prizes[0]

    response = await _post_complete_draw(
        client, test_user_token, test_project.id, gacha_set.id, test_target.id
    )

    assert response.status_code == 200
    assert len(response.json()["results"]) == 2
    await db_session.refresh(limited_file)
    assert limited_file.stock_quantity == 1
    assert limited_prize.file_id == limited_file.id


async def test_roll_complete_draw_skips_prize_already_drawn_in_exhaustible_set(
    client,
    db_session,
    test_user_token,
    test_user,
    test_project,
    test_target,
    test_target2,
):
    gacha_set, prizes = await _build_active_set(
        db_session, test_project, test_user, draw_mode="exhaustible_set", winning_stock=[None, None]
    )
    drawn_prize, remaining_prize = prizes[0][0], prizes[1][0]
    db_session.add(
        GachaRoll(
            gacha_set_id=gacha_set.id,
            target_id=test_target2.id,
            gacha_prize_id=drawn_prize.id,
            roll_number=1,
        )
    )
    await db_session.commit()

    response = await _post_complete_draw(
        client, test_user_token, test_project.id, gacha_set.id, test_target.id
    )

    assert response.status_code == 200
    results = response.json()["results"]
    assert [item["prize_id"] for item in results] == [remaining_prize.id]


async def test_roll_complete_draw_records_one_roll_per_emitted_prize(
    client,
    db_session,
    test_user_token,
    test_user,
    test_project,
    test_target,
):
    gacha_set, prizes = await _build_active_set(db_session, test_project, test_user)

    response = await _post_complete_draw(
        client, test_user_token, test_project.id, gacha_set.id, test_target.id
    )

    assert response.status_code == 200
    rolls = await _recorded_rolls(db_session, gacha_set.id, test_target.id)
    assert [roll.roll_number for roll in rolls] == [1, 2, 3]
    assert sorted(roll.gacha_prize_id for roll in rolls) == sorted(
        prize.id for prize, _ in prizes
    )


async def test_roll_complete_draw_records_complete_draw_type_on_rolls(
    client,
    db_session,
    test_user_token,
    test_user,
    test_project,
    test_target,
):
    gacha_set, _ = await _build_active_set(db_session, test_project, test_user)

    response = await _post_complete_draw(
        client, test_user_token, test_project.id, gacha_set.id, test_target.id
    )

    assert response.status_code == 200
    rolls = await _recorded_rolls(db_session, gacha_set.id, test_target.id)
    assert rolls
    assert {_draw_type(roll) for roll in rolls} == {"complete"}


async def test_roll_complete_draw_adds_won_files_to_target_distribution(
    client,
    db_session,
    test_user_token,
    test_user,
    test_project,
    test_target,
):
    gacha_set, prizes = await _build_active_set(db_session, test_project, test_user)

    response = await _post_complete_draw(
        client, test_user_token, test_project.id, gacha_set.id, test_target.id
    )

    assert response.status_code == 200
    result = await db_session.execute(
        select(Distribution).where(
            Distribution.project_id == test_project.id,
            Distribution.target_id == test_target.id,
        )
    )
    distribution = result.scalar_one()
    assert sorted(distribution.file_ids) == sorted(file.id for _, file in prizes)


async def test_roll_with_count_keeps_existing_behavior_and_normal_draw_type(
    client,
    db_session,
    test_user_token,
    test_user,
    test_project,
    test_target,
):
    """Boundary: an ordinary count roll keeps working and is not a complete draw."""
    gacha_set, _ = await _build_active_set(db_session, test_project, test_user)

    response = await client.post(
        ROLL_PATH.format(project_id=test_project.id, gacha_set_id=gacha_set.id),
        json={"target_id": test_target.id, "count": 3},
        headers=_headers(test_user_token),
    )

    assert response.status_code == 200
    data = response.json()
    assert data["total_rolls"] == 3
    assert len(data["results"]) == 3

    rolls = await _recorded_rolls(db_session, gacha_set.id, test_target.id)
    assert len(rolls) == 3
    assert "complete" not in {_draw_type(roll) for roll in rolls}


async def test_roll_complete_draw_rejects_count(
    client,
    test_user_token,
    test_user,
    test_project,
    test_target,
    db_session,
):
    gacha_set, _ = await _build_active_set(db_session, test_project, test_user)

    response = await client.post(
        ROLL_PATH.format(project_id=test_project.id, gacha_set_id=gacha_set.id),
        json={"target_id": test_target.id, "count": 3, COMPLETE_DRAW_FIELD: True},
        headers=_headers(test_user_token),
    )

    assert response.status_code == 422


async def test_roll_complete_draw_rejects_pt(
    client,
    test_user_token,
    test_user,
    test_project,
    test_target,
    db_session,
):
    gacha_set, _ = await _build_active_set(db_session, test_project, test_user)

    response = await client.post(
        ROLL_PATH.format(project_id=test_project.id, gacha_set_id=gacha_set.id),
        json={"target_id": test_target.id, "pt": 3, COMPLETE_DRAW_FIELD: True},
        headers=_headers(test_user_token),
    )

    assert response.status_code == 422


async def test_test_roll_complete_draw_does_not_persist_rolls_or_stock(
    client,
    db_session,
    test_user_token,
    test_user,
    test_project,
    test_target,
):
    gacha_set, prizes = await _build_active_set(
        db_session, test_project, test_user, winning_stock=[2, None]
    )
    limited_file = prizes[0][1]

    response = await _post_complete_draw(
        client,
        test_user_token,
        test_project.id,
        gacha_set.id,
        test_target.id,
        test_mode=True,
    )

    assert response.status_code == 200
    assert response.json()["draw_id"] is None
    assert await _recorded_rolls(db_session, gacha_set.id, test_target.id) == []
    await db_session.refresh(limited_file)
    assert limited_file.stock_quantity == 2
