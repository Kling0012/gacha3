from datetime import datetime, timezone

from fastapi import status
from httpx import AsyncClient
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.file import File
from app.models.gacha import (
    DeferredPityGrant,
    DrawMode,
    GachaDraw,
    GachaPityGrant,
    GachaPrize,
    GachaRoll,
    GachaSet,
    GachaSetStatus,
)
from app.models.project import Project
from app.models.target import Target


def auth_headers(token: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {token}"}


async def create_pity_history(
    db_session: AsyncSession,
    project: Project,
    target: Target,
    prize_file: File,
    grant_status: str,
    source_set: GachaSet | None = None,
) -> tuple[GachaSet, GachaPrize, GachaPityGrant | DeferredPityGrant]:
    gacha_set = GachaSet(
        project_id=project.id,
        name="Pity History Gacha",
        draw_mode=DrawMode.REPEATABLE.value,
        probability_mode="weight",
        status=GachaSetStatus.ACTIVE.value,
        pity_enabled=True,
        pity_count=1,
        source_set_id=source_set.id if source_set else None,
    )
    db_session.add(gacha_set)
    await db_session.flush()

    prize = GachaPrize(
        gacha_set_id=gacha_set.id,
        file_id=prize_file.id,
        name="Pity Prize",
        weight=1,
        is_lose=False,
    )
    db_session.add(prize)
    await db_session.flush()

    draw = GachaDraw(
        gacha_set_id=gacha_set.id,
        target_id=target.id,
        kind="single",
    )
    db_session.add(draw)
    await db_session.flush()

    roll = GachaRoll(
        gacha_set_id=gacha_set.id,
        target_id=target.id,
        gacha_prize_id=prize.id,
        roll_number=1,
        is_pity=True,
        draw_id=draw.id,
    )
    db_session.add(roll)

    if grant_status == "received":
        grant: GachaPityGrant | DeferredPityGrant = GachaPityGrant(
            gacha_set_id=gacha_set.id,
            target_id=target.id,
            gacha_prize_id=prize.id,
            status="received",
            granted_at=datetime.now(timezone.utc),
        )
    else:
        grant = DeferredPityGrant(
            gacha_set_id=gacha_set.id,
            target_id=target.id,
            gacha_prize_id=prize.id,
            status="pending",
        )
    db_session.add(grant)
    await db_session.commit()

    return gacha_set, prize, grant


async def count_rows(
    db_session: AsyncSession,
    model,
    column,
    values,
) -> int:
    result = await db_session.execute(
        select(func.count()).select_from(model).where(column.in_(values))
    )
    return result.scalar_one()


async def assert_project_rows_deleted(
    db_session: AsyncSession,
    project: Project,
    target: Target,
    prize_file: File,
    gacha_set: GachaSet,
    prize: GachaPrize,
    grant: GachaPityGrant | DeferredPityGrant,
) -> None:
    assert await count_rows(db_session, Project, Project.id, [project.id]) == 0
    assert await count_rows(db_session, Target, Target.id, [target.id]) == 0
    # 景品ファイルは配信者全体の景品ライブラリなので残る（2026-11-22）。上げたプロジェクトの記録だけ空になる
    assert await count_rows(db_session, File, File.id, [prize_file.id]) == 1
    assert (await db_session.scalars(select(File.project_id).where(File.id == prize_file.id).execution_options(populate_existing=True))).one() is None
    assert await count_rows(db_session, GachaSet, GachaSet.id, [gacha_set.id]) == 0
    assert await count_rows(db_session, GachaPrize, GachaPrize.id, [prize.id]) == 0
    assert await count_rows(db_session, GachaDraw, GachaDraw.gacha_set_id, [gacha_set.id]) == 0
    assert await count_rows(db_session, GachaRoll, GachaRoll.gacha_set_id, [gacha_set.id]) == 0
    assert await count_rows(
        db_session,
        type(grant),
        type(grant).gacha_set_id,
        [gacha_set.id],
    ) == 0


async def assert_gacha_rows_deleted(
    db_session: AsyncSession,
    gacha_set: GachaSet,
    prize: GachaPrize,
    grant: GachaPityGrant | DeferredPityGrant,
) -> None:
    assert await count_rows(db_session, GachaSet, GachaSet.id, [gacha_set.id]) == 0
    assert await count_rows(db_session, GachaPrize, GachaPrize.id, [prize.id]) == 0
    assert await count_rows(db_session, GachaDraw, GachaDraw.gacha_set_id, [gacha_set.id]) == 0
    assert await count_rows(db_session, GachaRoll, GachaRoll.gacha_set_id, [gacha_set.id]) == 0
    assert await count_rows(
        db_session,
        type(grant),
        type(grant).gacha_set_id,
        [gacha_set.id],
    ) == 0


async def test_project_delete_with_received_pity_grant_succeeds(
    client: AsyncClient,
    db_session: AsyncSession,
    test_project: Project,
    test_user_token: str,
    test_target: Target,
    test_file: File,
):
    gacha_set, prize, grant = await create_pity_history(
        db_session,
        test_project,
        test_target,
        test_file,
        "received",
    )

    response = await client.delete(
        f"/api/projects/{test_project.id}",
        headers=auth_headers(test_user_token),
    )

    assert response.status_code == status.HTTP_204_NO_CONTENT
    await assert_project_rows_deleted(
        db_session,
        test_project,
        test_target,
        test_file,
        gacha_set,
        prize,
        grant,
    )


async def test_project_delete_with_deferred_pity_grant_succeeds(
    client: AsyncClient,
    db_session: AsyncSession,
    test_project: Project,
    test_user_token: str,
    test_target: Target,
    test_file: File,
):
    gacha_set, prize, grant = await create_pity_history(
        db_session,
        test_project,
        test_target,
        test_file,
        "deferred",
    )

    response = await client.delete(
        f"/api/projects/{test_project.id}",
        headers=auth_headers(test_user_token),
    )

    assert response.status_code == status.HTTP_204_NO_CONTENT
    await assert_project_rows_deleted(
        db_session,
        test_project,
        test_target,
        test_file,
        gacha_set,
        prize,
        grant,
    )


async def test_gacha_delete_with_received_pity_grant_succeeds(
    client: AsyncClient,
    db_session: AsyncSession,
    test_project: Project,
    test_user_token: str,
    test_target: Target,
    test_file: File,
):
    gacha_set, prize, grant = await create_pity_history(
        db_session,
        test_project,
        test_target,
        test_file,
        "received",
    )

    response = await client.delete(
        f"/api/projects/{test_project.id}/gacha-sets/{gacha_set.id}",
        headers=auth_headers(test_user_token),
    )

    assert response.status_code == status.HTTP_204_NO_CONTENT
    await assert_gacha_rows_deleted(db_session, gacha_set, prize, grant)


async def test_gacha_delete_with_deferred_pity_grant_succeeds(
    client: AsyncClient,
    db_session: AsyncSession,
    test_project: Project,
    test_user_token: str,
    test_target: Target,
    test_file: File,
):
    gacha_set, prize, grant = await create_pity_history(
        db_session,
        test_project,
        test_target,
        test_file,
        "deferred",
    )

    response = await client.delete(
        f"/api/projects/{test_project.id}/gacha-sets/{gacha_set.id}",
        headers=auth_headers(test_user_token),
    )

    assert response.status_code == status.HTTP_204_NO_CONTENT
    await assert_gacha_rows_deleted(db_session, gacha_set, prize, grant)


async def test_gacha_delete_for_copied_set_with_pity_grant_succeeds(
    client: AsyncClient,
    db_session: AsyncSession,
    test_project: Project,
    test_user_token: str,
    test_target: Target,
    test_file: File,
):
    source_set = GachaSet(
        project_id=test_project.id,
        name="Source Gacha",
        draw_mode=DrawMode.REPEATABLE.value,
        status=GachaSetStatus.ACTIVE.value,
    )
    db_session.add(source_set)
    await db_session.commit()

    gacha_set, prize, grant = await create_pity_history(
        db_session,
        test_project,
        test_target,
        test_file,
        "received",
        source_set=source_set,
    )

    response = await client.delete(
        f"/api/projects/{test_project.id}/gacha-sets/{gacha_set.id}",
        headers=auth_headers(test_user_token),
    )

    assert response.status_code == status.HTTP_204_NO_CONTENT
    await assert_gacha_rows_deleted(db_session, gacha_set, prize, grant)
    assert await count_rows(db_session, GachaSet, GachaSet.id, [source_set.id]) == 1
