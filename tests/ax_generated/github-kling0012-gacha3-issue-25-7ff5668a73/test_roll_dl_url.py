"""roll 応答の dl_url と、プロジェクト境界・アーカイブ済みの振る舞いを確かめる。"""

from httpx import AsyncClient
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.file import File
from app.models.gacha import GachaPrize, GachaRoll, GachaSet, GachaSetStatus
from app.models.project import Project
from app.models.target import Target
from app.models.user import User


ROLL_PATH = "/api/projects/{project_id}/gacha-sets/{gacha_set_id}/roll"
TEST_ROLL_PATH = "/api/projects/{project_id}/gacha-sets/{gacha_set_id}/test-roll"
TARGETS_PATH = "/api/projects/{project_id}/targets"


async def _create_active_set(
    db_session: AsyncSession,
    project_id: int,
    file_id: int,
    *,
    name: str = "example-active-set",
) -> GachaSet:
    gacha_set = GachaSet(
        project_id=project_id,
        name=name,
        draw_mode="repeatable",
        status=GachaSetStatus.ACTIVE.value,
    )
    db_session.add(gacha_set)
    await db_session.flush()

    prize = GachaPrize(
        gacha_set_id=gacha_set.id,
        file_id=file_id,
        name="example-prize",
        weight=100,
        is_lose=False,
    )
    db_session.add(prize)
    await db_session.commit()
    await db_session.refresh(gacha_set)
    return gacha_set


async def _create_file(
    db_session: AsyncSession,
    project_id: int,
    user_id: int,
) -> File:
    file = File(
        project_id=project_id,
        filename="example-other-project-file.bin",
        original_name="example-other-project-file.bin",
        file_path="/tmp/example-other-project-file.bin",
        file_size=1,
        mime_type="application/octet-stream",
        uploaded_by=user_id,
    )
    db_session.add(file)
    await db_session.commit()
    await db_session.refresh(file)
    return file


async def _create_target(
    db_session: AsyncSession,
    project_id: int,
    *,
    name: str,
    dl_token: str,
    is_archived: bool = False,
) -> Target:
    target = Target(
        project_id=project_id,
        name=name,
        dl_token=dl_token,
        is_archived=is_archived,
    )
    db_session.add(target)
    await db_session.commit()
    await db_session.refresh(target)
    return target


async def _roll(
    client: AsyncClient,
    token: str,
    project_id: int,
    gacha_set_id: int,
    target_id: int,
    *,
    test_roll: bool = False,
):
    path = TEST_ROLL_PATH if test_roll else ROLL_PATH
    return await client.post(
        path.format(project_id=project_id, gacha_set_id=gacha_set_id),
        json={"target_id": target_id, "count": 1},
        headers={"Authorization": f"Bearer {token}"},
    )


async def _target_listing_dl_url(
    client: AsyncClient,
    token: str,
    project_id: int,
    target_id: int,
) -> str:
    response = await client.get(
        TARGETS_PATH.format(project_id=project_id),
        headers={"Authorization": f"Bearer {token}"},
    )
    assert response.status_code == 200
    return next(
        item["dl_url"]
        for item in response.json()["items"]
        if item["id"] == target_id
    )


async def test_roll_response_dl_url_matches_target_listing(
    client: AsyncClient,
    test_user_token: str,
    test_project: Project,
    test_target: Target,
    test_file,
    db_session: AsyncSession,
):
    gacha_set = await _create_active_set(
        db_session, test_project.id, test_file.id
    )

    roll_response = await _roll(
        client,
        test_user_token,
        test_project.id,
        gacha_set.id,
        test_target.id,
    )

    assert roll_response.status_code == 200
    listing_dl_url = await _target_listing_dl_url(
        client, test_user_token, test_project.id, test_target.id
    )
    assert roll_response.json()["dl_url"] == listing_dl_url


async def test_test_roll_response_dl_url_is_null(
    client: AsyncClient,
    test_user_token: str,
    test_project: Project,
    test_target: Target,
    test_file,
    db_session: AsyncSession,
):
    gacha_set = await _create_active_set(
        db_session, test_project.id, test_file.id
    )

    response = await _roll(
        client,
        test_user_token,
        test_project.id,
        gacha_set.id,
        test_target.id,
        test_roll=True,
    )

    assert response.status_code == 200
    assert response.json()["dl_url"] is None


async def test_roll_with_archived_target_is_rejected(
    client: AsyncClient,
    test_user_token: str,
    test_project: Project,
    test_file,
    db_session: AsyncSession,
):
    archived_target = await _create_target(
        db_session,
        test_project.id,
        name="example-archived-viewer",
        dl_token="example-archived-target-token",
        is_archived=True,
    )
    gacha_set = await _create_active_set(
        db_session, test_project.id, test_file.id
    )

    response = await _roll(
        client,
        test_user_token,
        test_project.id,
        gacha_set.id,
        archived_target.id,
    )

    assert response.status_code == 400
    assert "アーカイブ" in response.json()["detail"]


async def test_test_roll_with_archived_target_is_rejected(
    client: AsyncClient,
    test_user_token: str,
    test_project: Project,
    test_file,
    db_session: AsyncSession,
):
    archived_target = await _create_target(
        db_session,
        test_project.id,
        name="example-archived-viewer",
        dl_token="example-archived-target-token",
        is_archived=True,
    )
    gacha_set = await _create_active_set(
        db_session, test_project.id, test_file.id
    )

    response = await _roll(
        client,
        test_user_token,
        test_project.id,
        gacha_set.id,
        archived_target.id,
        test_roll=True,
    )

    assert response.status_code == 400
    assert "アーカイブ" in response.json()["detail"]


async def test_roll_with_target_from_another_project_returns_404(
    client: AsyncClient,
    test_user_token: str,
    test_project: Project,
    test_other_project: Project,
    test_file,
    db_session: AsyncSession,
):
    other_target = await _create_target(
        db_session,
        test_other_project.id,
        name="example-other-project-viewer",
        dl_token="example-other-project-target-token",
    )
    gacha_set = await _create_active_set(
        db_session, test_project.id, test_file.id
    )

    response = await _roll(
        client,
        test_user_token,
        test_project.id,
        gacha_set.id,
        other_target.id,
    )

    assert response.status_code == 404


async def test_roll_with_gacha_set_from_another_project_returns_404(
    client: AsyncClient,
    test_user_token: str,
    test_project: Project,
    test_other_project: Project,
    test_other_user: User,
    test_target: Target,
    db_session: AsyncSession,
):
    other_file = await _create_file(db_session, test_other_project.id, test_other_user.id)
    other_set = await _create_active_set(
        db_session,
        test_other_project.id,
        other_file.id,
        name="example-other-project-set",
    )

    response = await _roll(
        client,
        test_user_token,
        test_project.id,
        other_set.id,
        test_target.id,
    )

    assert response.status_code == 404


async def test_roll_with_gacha_set_and_target_from_another_project_returns_404(
    client: AsyncClient,
    test_user_token: str,
    test_project: Project,
    test_other_project: Project,
    test_other_user: User,
    db_session: AsyncSession,
):
    other_target = await _create_target(
        db_session,
        test_other_project.id,
        name="example-other-project-viewer",
        dl_token="example-other-project-target-token",
    )
    other_file = await _create_file(db_session, test_other_project.id, test_other_user.id)
    other_set = await _create_active_set(
        db_session,
        test_other_project.id,
        other_file.id,
        name="example-other-project-set",
    )

    response = await _roll(
        client,
        test_user_token,
        test_project.id,
        other_set.id,
        other_target.id,
    )

    assert response.status_code == 404


async def test_cross_project_roll_does_not_create_roll_record(
    client: AsyncClient,
    test_user_token: str,
    test_project: Project,
    test_other_project: Project,
    test_other_user: User,
    db_session: AsyncSession,
):
    other_target = await _create_target(
        db_session,
        test_other_project.id,
        name="example-other-project-viewer",
        dl_token="example-other-project-target-token",
    )
    other_file = await _create_file(db_session, test_other_project.id, test_other_user.id)
    other_set = await _create_active_set(
        db_session,
        test_other_project.id,
        other_file.id,
        name="example-other-project-set",
    )

    await _roll(
        client,
        test_user_token,
        test_project.id,
        other_set.id,
        other_target.id,
    )

    roll_count = await db_session.scalar(
        select(func.count())
        .select_from(GachaRoll)
        .where(
            GachaRoll.gacha_set_id == other_set.id,
            GachaRoll.target_id == other_target.id,
        )
    )
    assert roll_count == 0


async def test_roll_with_target_from_another_project_does_not_expose_its_dl_token(
    client: AsyncClient,
    test_user_token: str,
    test_project: Project,
    test_other_project: Project,
    test_file,
    db_session: AsyncSession,
):
    other_target = await _create_target(
        db_session,
        test_other_project.id,
        name="example-other-project-viewer",
        dl_token="example-other-project-target-token",
    )
    gacha_set = await _create_active_set(
        db_session, test_project.id, test_file.id
    )

    response = await _roll(
        client,
        test_user_token,
        test_project.id,
        gacha_set.id,
        other_target.id,
    )

    assert response.status_code == 404
    assert other_target.dl_token not in response.text
