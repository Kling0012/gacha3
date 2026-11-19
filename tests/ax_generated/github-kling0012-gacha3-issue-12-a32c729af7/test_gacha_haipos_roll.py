"""Behavior contract for haipos free extra rolls."""

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.file import File
from app.models.gacha import DrawMode, GachaPrize, GachaRoll, GachaSet, GachaSetStatus
from app.models.project import Project
from app.models.target import Target


def _headers(token: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {token}"}


async def _create_gacha(
    db_session: AsyncSession,
    project: Project,
    file: File,
    *,
    haipos_free_rolls: int | None,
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
    gacha_set.haipos_free_rolls = haipos_free_rolls
    prize = GachaPrize(
        gacha_set=gacha_set,
        file_id=file.id,
        name="Haipos Prize",
        weight=1,
        is_lose=False,
        point_value=0,
    )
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
    count: int = 1,
    pt: int | None = None,
    haipos: bool | None = None,
):
    payload = {"target_id": target.id, "count": count, "haipos": haipos}
    if pt is not None:
        payload = {"target_id": target.id, "pt": pt, "haipos": haipos}
    return await client.post(
        f"/api/projects/{project.id}/gacha-sets/{gacha_set.id}/roll",
        json=payload,
        headers=_headers(token),
    )


async def test_haipos_roll_without_flag_keeps_requested_roll_count(
    client,
    db_session,
    test_user_token,
    test_project,
    test_file,
    test_target,
):
    gacha_set = await _create_gacha(
        db_session, test_project, test_file, haipos_free_rolls=2
    )

    response = await client.post(
        f"/api/projects/{test_project.id}/gacha-sets/{gacha_set.id}/roll",
        json={"target_id": test_target.id, "count": 2},
        headers=_headers(test_user_token),
    )

    assert response.status_code == 200
    assert response.json()["total_rolls"] == 2
    assert len(response.json()["results"]) == 2


async def test_haipos_roll_with_true_adds_configured_free_extra_rolls(
    client,
    db_session,
    test_user_token,
    test_project,
    test_file,
    test_target,
):
    gacha_set = await _create_gacha(
        db_session, test_project, test_file, haipos_free_rolls=2
    )

    response = await _roll(
        client,
        test_project,
        gacha_set,
        test_target,
        test_user_token,
        count=2,
        haipos=True,
    )

    assert response.status_code == 200
    assert response.json()["total_rolls"] == 4
    assert len(response.json()["results"]) == 4


async def test_haipos_free_extra_rolls_do_not_consume_paid_points(
    client,
    db_session,
    test_user_token,
    test_project,
    test_file,
    test_target,
):
    gacha_set = await _create_gacha(
        db_session, test_project, test_file, haipos_free_rolls=2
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
    assert response.json()["total_rolls"] == 4
    assert response.json()["pt_spent"] == 2
    result = await db_session.execute(
        select(GachaRoll).where(GachaRoll.gacha_set_id == gacha_set.id)
    )
    rolls = list(result.scalars())
    assert sorted(roll.pt_spent for roll in rolls) == [0, 0, 1, 1]
    assert sorted(roll.is_free_draw for roll in rolls) == [False, False, True, True]


async def test_haipos_free_extra_rolls_are_recorded_as_haipos_rolls(
    client,
    db_session,
    test_user_token,
    test_project,
    test_file,
    test_target,
):
    gacha_set = await _create_gacha(
        db_session, test_project, test_file, haipos_free_rolls=2
    )

    response = await _roll(
        client,
        test_project,
        gacha_set,
        test_target,
        test_user_token,
        count=2,
        haipos=True,
    )

    assert response.status_code == 200
    assert response.json().get("haipos_rolls") == 2
    result = await db_session.execute(
        select(GachaRoll).where(GachaRoll.gacha_set_id == gacha_set.id)
    )
    rolls = list(result.scalars())
    assert sum(bool(getattr(roll, "is_haipos", False)) for roll in rolls) == 2


async def test_haipos_roll_rejects_null_flag_on_haipos_gacha(
    client,
    db_session,
    test_user_token,
    test_project,
    test_file,
    test_target,
):
    gacha_set = await _create_gacha(
        db_session, test_project, test_file, haipos_free_rolls=2
    )

    response = await _roll(
        client,
        test_project,
        gacha_set,
        test_target,
        test_user_token,
        count=1,
        haipos=None,
    )

    assert response.status_code == 422


async def test_haipos_roll_with_false_does_not_add_free_extra_rolls(
    client,
    db_session,
    test_user_token,
    test_project,
    test_file,
    test_target,
):
    gacha_set = await _create_gacha(
        db_session, test_project, test_file, haipos_free_rolls=2
    )

    response = await _roll(
        client,
        test_project,
        gacha_set,
        test_target,
        test_user_token,
        count=2,
        haipos=False,
    )

    assert response.status_code == 200
    assert response.json()["total_rolls"] == 2


async def test_haipos_roll_on_gacha_without_free_rolls_adds_no_extra_rolls(
    client,
    db_session,
    test_user_token,
    test_project,
    test_file,
    test_target,
):
    gacha_set = await _create_gacha(
        db_session, test_project, test_file, haipos_free_rolls=None
    )

    response = await _roll(
        client,
        test_project,
        gacha_set,
        test_target,
        test_user_token,
        count=2,
        haipos=True,
    )

    assert response.status_code == 200
    assert response.json()["total_rolls"] == 2


async def test_haipos_free_extra_rolls_count_toward_pity_threshold(
    client,
    db_session,
    test_user_token,
    test_project,
    test_file,
    test_target,
):
    gacha_set = await _create_gacha(
        db_session,
        test_project,
        test_file,
        haipos_free_rolls=2,
        pity_count=3,
    )

    response = await _roll(
        client,
        test_project,
        gacha_set,
        test_target,
        test_user_token,
        count=1,
        haipos=True,
    )

    assert response.status_code == 200
    assert response.json()["total_rolls"] == 3
    assert response.json()["is_pity"] is True
async def test_haipos_free_extra_rolls_are_counted_toward_next_pity_counter(
    client,
    db_session,
    test_user_token,
    test_project,
    test_file,
    test_target,
):
    gacha_set = await _create_gacha(
        db_session,
        test_project,
        test_file,
        haipos_free_rolls=1,
        pity_count=3,
    )

    response = await _roll(
        client,
        test_project,
        gacha_set,
        test_target,
        test_user_token,
        count=1,
        haipos=True,
    )

    assert response.status_code == 200

    response = await _roll(
        client,
        test_project,
        gacha_set,
        test_target,
        test_user_token,
        count=1,
        haipos=False,
    )

    assert response.status_code == 200
    assert response.json()["is_pity"] is True


async def test_create_gacha_set_persists_haipos_free_rolls(
    client,
    db_session,
    test_user_token,
    test_project,
):
    response = await client.post(
        f"/api/projects/{test_project.id}/gacha-sets",
        json={
            "name": "Configured Haipos Gacha",
            "haipos_free_rolls": 2,
        },
        headers={"Authorization": f"Bearer {test_user_token}"},
    )

    assert response.status_code == 201
    assert response.json()["haipos_free_rolls"] == 2

    gacha_set = await db_session.get(GachaSet, response.json()["id"])
    assert gacha_set is not None
    assert gacha_set.haipos_free_rolls == 2
