"""Behavior contract for deferred pity grants with out-of-stock prizes."""

from pathlib import Path

import re
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.database import Base
from app.models.file import File
from app.models.gacha import DrawMode, GachaPrize, GachaSet, GachaSetStatus
from app.models.project import Project
from app.models.target import Target


def _headers(token: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {token}"}


async def _create_gacha(
    db_session: AsyncSession,
    project: Project,
    file: File,
    *,
    name: str,
    stock_quantity: int | None,
) -> GachaSet:
    gacha_set = GachaSet(
        project_id=project.id,
        name=name,
        draw_mode=DrawMode.REPEATABLE.value,
        probability_mode="weight",
        status=GachaSetStatus.ACTIVE.value,
        pity_enabled=True,
        pity_count=2,
    )
    prize = GachaPrize(
        gacha_set=gacha_set,
        file_id=file.id,
        name=f"{name} Prize",
        weight=1,
        is_lose=False,
    )
    file.stock_quantity = stock_quantity
    db_session.add_all([gacha_set, prize])
    await db_session.commit()
    return gacha_set


async def _roll(
    client,
    project: Project,
    gacha_set: GachaSet,
    target: Target,
    token: str,
    *,
    count: int,
    is_test: bool = False,
):
    endpoint = "test-roll" if is_test else "roll"
    return await client.post(
        f"/api/projects/{project.id}/gacha-sets/{gacha_set.id}/{endpoint}",
        json={"target_id": target.id, "count": count},
        headers=_headers(token),
    )


def _pity_grant_table():
    table = Base.metadata.tables.get("gacha_pity_grants")
    if table is None:
        raise AssertionError("gacha_pity_grants table is not registered")
    return table


async def _count_pity_grants(db_session: AsyncSession) -> int:
    rows = (await db_session.execute(select(_pity_grant_table()))).all()
    return len(rows)


def test_migration_creates_gacha_pity_grants_table():
    versions_dir = Path(__file__).resolve().parents[3] / "backend" / "alembic" / "versions"
    migration_sources = [path.read_text() for path in versions_dir.glob("*.py")]

    assert any(
        re.search(
            r"op\.create_table\(\s*[\"']gacha_pity_grants[\"']",
            source,
        )
        for source in migration_sources
    )


async def test_pity_draw_with_no_candidates_defers_grant(
    client,
    db_session: AsyncSession,
    test_user_token: str,
    test_project: Project,
    test_file: File,
    test_target: Target,
):
    gacha_set = await _create_gacha(
        db_session, test_project, test_file, name="Deferred", stock_quantity=0
    )

    response = await _roll(
        client, test_project, gacha_set, test_target, test_user_token, count=2
    )

    assert response.status_code == 200
    assert response.json()["results"] == []
    assert response.json()["is_pity"] is True
    assert await _count_pity_grants(db_session) == 1
    assert test_file.stock_quantity == 0


async def test_deferred_grant_emits_on_next_available_draw(
    client,
    db_session: AsyncSession,
    test_user_token: str,
    test_project: Project,
    test_file: File,
    test_target: Target,
):
    gacha_set = await _create_gacha(
        db_session, test_project, test_file, name="Deferred Next", stock_quantity=0
    )
    first = await _roll(
        client, test_project, gacha_set, test_target, test_user_token, count=2
    )
    assert await _count_pity_grants(db_session) == 1

    test_file.stock_quantity = None
    await db_session.commit()
    second = await _roll(
        client, test_project, gacha_set, test_target, test_user_token, count=1
    )

    assert first.status_code == 200
    assert second.status_code == 200
    assert second.json()["total_rolls"] == 1
    assert len(second.json()["results"]) == 1
    assert second.json()["results"][0]["is_pity"] is True
    assert second.json()["results"][0]["file_id"] == test_file.id


async def test_emitted_deferred_grant_does_not_emit_again(
    client,
    db_session: AsyncSession,
    test_user_token: str,
    test_project: Project,
    test_file: File,
    test_target: Target,
):
    gacha_set = await _create_gacha(
        db_session, test_project, test_file, name="Deferred Once", stock_quantity=0
    )
    await _roll(client, test_project, gacha_set, test_target, test_user_token, count=2)
    test_file.stock_quantity = None
    await db_session.commit()
    second = await _roll(
        client, test_project, gacha_set, test_target, test_user_token, count=1
    )
    assert second.json()["results"][0]["is_pity"] is True

    third = await _roll(
        client, test_project, gacha_set, test_target, test_user_token, count=1
    )

    assert third.status_code == 200
    assert third.json()["is_pity"] is False
    assert third.json()["total_rolls"] == 0
    assert third.json()["results"] == []


async def test_deferred_grant_is_not_consumed_by_other_target(
    client,
    db_session: AsyncSession,
    test_user_token: str,
    test_project: Project,
    test_file: File,
    test_target: Target,
    test_target2: Target,
):
    gacha_set = await _create_gacha(
        db_session, test_project, test_file, name="Target Scoped", stock_quantity=0
    )
    await _roll(client, test_project, gacha_set, test_target, test_user_token, count=2)
    test_file.stock_quantity = None
    await db_session.commit()

    other = await _roll(
        client, test_project, gacha_set, test_target2, test_user_token, count=1
    )
    owner = await _roll(
        client, test_project, gacha_set, test_target, test_user_token, count=1
    )

    assert other.status_code == 200
    assert other.json()["results"] == []
    assert other.json()["is_pity"] is False
    assert owner.status_code == 200
    assert owner.json()["results"][0]["is_pity"] is True


async def test_deferred_grant_is_not_consumed_by_other_gacha_set(
    client,
    db_session: AsyncSession,
    test_user_token: str,
    test_project: Project,
    test_file: File,
    test_file2: File,
    test_target: Target,
):
    deferred_set = await _create_gacha(
        db_session,
        test_project,
        test_file,
        name="Set Scoped Deferred",
        stock_quantity=0,
    )
    normal_set = await _create_gacha(
        db_session,
        test_project,
        test_file2,
        name="Set Scoped Normal",
        stock_quantity=None,
    )
    await _roll(
        client, test_project, deferred_set, test_target, test_user_token, count=2
    )

    normal = await _roll(
        client, test_project, normal_set, test_target, test_user_token, count=1
    )
    deferred = await _roll(
        client, test_project, deferred_set, test_target, test_user_token, count=1
    )

    assert normal.status_code == 200
    assert normal.json()["results"][0]["is_pity"] is False
    assert deferred.status_code == 200
    assert deferred.json()["results"][0]["is_pity"] is True


async def test_disabled_pity_draw_does_not_create_pending_grant(
    client,
    db_session: AsyncSession,
    test_user_token: str,
    test_project: Project,
    test_file: File,
    test_target: Target,
):
    gacha_set = await _create_gacha(
        db_session, test_project, test_file, name="Pity Disabled", stock_quantity=0
    )
    gacha_set.pity_enabled = False
    await db_session.commit()

    response = await _roll(
        client, test_project, gacha_set, test_target, test_user_token, count=2
    )

    assert response.status_code == 200
    assert response.json()["is_pity"] is False
    assert await _count_pity_grants(db_session) == 0


async def test_test_roll_does_not_create_pending_grant(
    client,
    db_session: AsyncSession,
    test_user_token: str,
    test_project: Project,
    test_file: File,
    test_target: Target,
):
    gacha_set = await _create_gacha(
        db_session, test_project, test_file, name="Test Roll Only", stock_quantity=0
    )

    response = await _roll(
        client,
        test_project,
        gacha_set,
        test_target,
        test_user_token,
        count=2,
        is_test=True,
    )

    assert response.status_code == 200
    assert response.json()["is_pity"] is True
    assert await _count_pity_grants(db_session) == 0
