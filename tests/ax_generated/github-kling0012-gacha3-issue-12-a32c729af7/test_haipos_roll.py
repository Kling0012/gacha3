"""Behavior contract for the haipos roll flag."""

from sqlalchemy import func, select, text, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.file import File
from app.models.gacha import DrawMode, GachaPrize, GachaRoll, GachaSet, GachaSetStatus
from app.models.project import Project
from app.models.target import Target


ROLL_PATH = "/api/projects/{project_id}/gacha-sets/{gacha_set_id}/roll"
TEST_ROLL_PATH = "/api/projects/{project_id}/gacha-sets/{gacha_set_id}/test-roll"


def _headers(token: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {token}"}


async def _create_haipos_gacha(
    db_session: AsyncSession,
    project: Project,
    file: File,
    *,
    free_roll_count: int,
    pity_count: int | None = None,
) -> GachaSet:
    gacha_set = GachaSet(
        project_id=project.id,
        name="Haipos Gacha",
        draw_mode=DrawMode.REPEATABLE.value,
        probability_mode="weight",
        status=GachaSetStatus.ACTIVE.value,
        pity_enabled=pity_count is not None,
        pity_count=pity_count,
    )
    gacha_set.free_roll_count = free_roll_count
    lose_prize = GachaPrize(
        gacha_set=gacha_set,
        name="example-lose-prize",
        weight=1,
        is_lose=True,
        lose_message="example-lose-message",
        point_value=1,
    )
    db_session.add_all([gacha_set, lose_prize])
    await db_session.commit()
    await db_session.refresh(gacha_set)
    return gacha_set


async def _make_free_roll_count_nullable(db_session: AsyncSession) -> None:
    connection = await db_session.connection()
    table_sql = await connection.scalar(
        text("SELECT sql FROM sqlite_master WHERE type = 'table' AND name = 'gacha_sets'")
    )
    if "free_roll_count INTEGER NOT NULL" not in table_sql:
        return

    await connection.exec_driver_sql("PRAGMA writable_schema = ON")
    await connection.exec_driver_sql(
        "UPDATE sqlite_master SET sql = replace("
        "sql, 'free_roll_count INTEGER NOT NULL', 'free_roll_count INTEGER') "
        "WHERE type = 'table' AND name = 'gacha_sets'"
    )
    schema_version = await connection.scalar(text("PRAGMA schema_version"))
    await connection.exec_driver_sql(f"PRAGMA schema_version = {schema_version + 1}")
    await connection.exec_driver_sql("PRAGMA writable_schema = OFF")
    await db_session.commit()


async def _roll(
    client,
    project: Project,
    gacha_set: GachaSet,
    target: Target,
    token: str,
    *,
    pt: int,
    haipos: bool | None = None,
    is_test: bool = False,
):
    payload: dict = {"target_id": target.id, "pt": pt}
    if haipos is not None:
        payload["haipos"] = haipos
    path = TEST_ROLL_PATH if is_test else ROLL_PATH
    return await client.post(
        path.format(project_id=project.id, gacha_set_id=gacha_set.id),
        json=payload,
        headers=_headers(token),
    )


async def _roll_flags(db_session: AsyncSession, gacha_set_id: int) -> list[bool]:
    query = (
        select(GachaRoll.is_free_draw)
        .where(GachaRoll.gacha_set_id == gacha_set_id)
        .order_by(GachaRoll.roll_number)
    )
    return list((await db_session.execute(query)).scalars().all())


async def _roll_count(db_session: AsyncSession, gacha_set_id: int) -> int:
    return await db_session.scalar(
        select(func.count()).select_from(GachaRoll).where(
            GachaRoll.gacha_set_id == gacha_set_id
        )
    ) or 0


async def test_haipos_adds_configured_free_rolls_without_extra_pt(
    client,
    db_session: AsyncSession,
    test_user_token: str,
    test_project: Project,
    test_target: Target,
    test_file: File,
):
    gacha_set = await _create_haipos_gacha(
        db_session, test_project, test_file, free_roll_count=2
    )

    response = await _roll(
        client,
        test_project,
        gacha_set,
        test_target,
        test_user_token,
        pt=2,
        haipos=True,
    )

    assert response.status_code == 200
    body = response.json()
    assert body["total_rolls"] == 4
    assert body["pt_spent"] == 2
    assert body["summary"]["point_total"] == 2
    assert await _roll_flags(db_session, gacha_set.id) == [False, False, True, True]


async def test_haipos_free_rolls_count_toward_pity_ceiling(
    client,
    db_session: AsyncSession,
    test_user_token: str,
    test_project: Project,
    test_target: Target,
    test_file: File,
):
    gacha_set = await _create_haipos_gacha(
        db_session, test_project, test_file, free_roll_count=2, pity_count=4
    )

    response = await _roll(
        client,
        test_project,
        gacha_set,
        test_target,
        test_user_token,
        pt=2,
        haipos=True,
    )

    assert response.status_code == 200
    body = response.json()
    assert body["total_rolls"] == 4
    assert body["is_pity"] is True
    assert await _roll_flags(db_session, gacha_set.id) == [False, False, True, True]


async def test_roll_without_haipos_keeps_existing_roll_count(
    client,
    db_session: AsyncSession,
    test_user_token: str,
    test_project: Project,
    test_target: Target,
    test_file: File,
):
    gacha_set = await _create_haipos_gacha(
        db_session, test_project, test_file, free_roll_count=2
    )

    response = await _roll(
        client,
        test_project,
        gacha_set,
        test_target,
        test_user_token,
        pt=2,
    )

    assert response.status_code == 200
    body = response.json()
    assert body["total_rolls"] == 2
    assert body["pt_spent"] == 2
    assert await _roll_flags(db_session, gacha_set.id) == [False, False]


async def test_haipos_false_does_not_add_free_rolls(
    client,
    db_session: AsyncSession,
    test_user_token: str,
    test_project: Project,
    test_target: Target,
    test_file: File,
):
    gacha_set = await _create_haipos_gacha(
        db_session, test_project, test_file, free_roll_count=2
    )

    response = await _roll(
        client,
        test_project,
        gacha_set,
        test_target,
        test_user_token,
        pt=2,
        haipos=False,
    )

    assert response.status_code == 200
    body = response.json()
    assert body["total_rolls"] == 2
    assert body["pt_spent"] == 2
    assert await _roll_flags(db_session, gacha_set.id) == [False, False]


async def test_haipos_with_null_free_roll_count_returns_422(
    client,
    db_session: AsyncSession,
    test_user_token: str,
    test_project: Project,
    test_target: Target,
    test_file: File,
):
    gacha_set = await _create_haipos_gacha(
        db_session, test_project, test_file, free_roll_count=1
    )
    await _make_free_roll_count_nullable(db_session)
    await db_session.execute(
        update(GachaSet)
        .where(GachaSet.id == gacha_set.id)
        .values(free_roll_count=None)
    )
    await db_session.commit()

    response = await _roll(
        client,
        test_project,
        gacha_set,
        test_target,
        test_user_token,
        pt=2,
        haipos=True,
    )

    assert response.status_code == 422
    assert await _roll_count(db_session, gacha_set.id) == 0


async def test_haipos_with_zero_free_roll_count_returns_422(
    client,
    db_session: AsyncSession,
    test_user_token: str,
    test_project: Project,
    test_target: Target,
    test_file: File,
):
    gacha_set = await _create_haipos_gacha(
        db_session, test_project, test_file, free_roll_count=0
    )

    response = await _roll(
        client,
        test_project,
        gacha_set,
        test_target,
        test_user_token,
        pt=2,
        haipos=True,
    )

    assert response.status_code == 422
    assert await _roll_count(db_session, gacha_set.id) == 0


async def test_haipos_test_roll_adds_free_results_without_rolls(
    client,
    db_session: AsyncSession,
    test_user_token: str,
    test_project: Project,
    test_target: Target,
    test_file: File,
):
    gacha_set = await _create_haipos_gacha(
        db_session, test_project, test_file, free_roll_count=2
    )
    rolls_before = await _roll_count(db_session, gacha_set.id)

    response = await _roll(
        client,
        test_project,
        gacha_set,
        test_target,
        test_user_token,
        pt=2,
        haipos=True,
        is_test=True,
    )

    assert response.status_code == 200
    body = response.json()
    assert body["total_rolls"] == 4
    assert body["pt_spent"] == 2
    assert body["draw_id"] is None
    assert await _roll_count(db_session, gacha_set.id) == rolls_before