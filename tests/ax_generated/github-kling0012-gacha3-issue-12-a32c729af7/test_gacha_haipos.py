from sqlalchemy import select

from app.models.gacha import GachaDraw, GachaPrize, GachaRoll, GachaSet, GachaSetStatus
from app.models.file import File


def _headers(token: str) -> dict:
    return {"Authorization": f"Bearer {token}"}


def _roll_url(project_id: int, gacha_set_id: int) -> str:
    return f"/api/projects/{project_id}/gacha-sets/{gacha_set_id}/roll?detail=rolls"


async def _create_active_gacha(
    db_session,
    project_id: int,
    file_id: int,
    *,
    free_roll_count: int = 0,
    pity_count: int | None = None,
    pity_counts_free: bool = False,
) -> GachaSet:
    gacha_set = GachaSet(
        project_id=project_id,
        name="Haipos Gacha",
        draw_mode="repeatable",
        status=GachaSetStatus.ACTIVE.value,
        free_roll_count=free_roll_count,
        pity_enabled=pity_count is not None,
        pity_count=pity_count,
        pity_counts_free=pity_counts_free,
    )
    db_session.add(gacha_set)
    await db_session.flush()
    db_session.add(
        GachaPrize(
            gacha_set_id=gacha_set.id,
            file_id=file_id,
            name="Haipos Prize",
            weight=100,
            is_lose=False,
        )
    )
    await db_session.commit()
    await db_session.refresh(gacha_set)
    return gacha_set


async def _request_roll(
    client,
    token: str,
    project_id: int,
    gacha_set_id: int,
    target_id: int,
    payload: dict,
):
    return await client.post(
        _roll_url(project_id, gacha_set_id),
        json={"target_id": target_id, **payload},
        headers=_headers(token),
    )


async def _select_rolls(db_session, gacha_set_id: int) -> list[GachaRoll]:
    # 1 回の引きを 1 行にまとめた（2026-11-22）後は、古い形・新しい形の両方の 1 連を roll_store で読む
    from app.services import roll_store
    return await roll_store.rolls_for(db_session, gacha_set_ids=[gacha_set_id])


async def test_roll_without_haipos_keeps_existing_roll_count(
    client,
    db_session,
    test_user_token,
    test_project,
    test_target,
    test_file: File,
):
    gacha_set = await _create_active_gacha(
        db_session, test_project.id, test_file.id, free_roll_count=2
    )

    response = await _request_roll(
        client,
        test_user_token,
        test_project.id,
        gacha_set.id,
        test_target.id,
        {"count": 2},
    )

    assert response.status_code == 200
    assert response.json()["total_rolls"] == 2


async def test_roll_with_haipos_false_keeps_existing_paid_roll_count(
    client,
    db_session,
    test_user_token,
    test_project,
    test_target,
    test_file: File,
):
    gacha_set = await _create_active_gacha(
        db_session, test_project.id, test_file.id, free_roll_count=2
    )

    response = await _request_roll(
        client,
        test_user_token,
        test_project.id,
        gacha_set.id,
        test_target.id,
        {"pt": 3, "haipos": False},
    )

    assert response.status_code == 200
    body = response.json()
    assert body["total_rolls"] == 3
    assert body["pt_spent"] == 3


async def test_roll_with_haipos_adds_configured_free_rolls(
    client,
    db_session,
    test_user_token,
    test_project,
    test_target,
    test_file: File,
):
    gacha_set = await _create_active_gacha(
        db_session, test_project.id, test_file.id, free_roll_count=2
    )

    response = await _request_roll(
        client,
        test_user_token,
        test_project.id,
        gacha_set.id,
        test_target.id,
        {"count": 3, "haipos": True},
    )

    assert response.status_code == 200
    body = response.json()
    assert body["total_rolls"] == 5
    assert len(body["results"]) == 5


async def test_roll_with_haipos_records_free_rolls_separately(
    client,
    db_session,
    test_user_token,
    test_project,
    test_target,
    test_file: File,
):
    gacha_set = await _create_active_gacha(
        db_session, test_project.id, test_file.id, free_roll_count=2
    )

    response = await _request_roll(
        client,
        test_user_token,
        test_project.id,
        gacha_set.id,
        test_target.id,
        {"count": 3, "haipos": True},
    )

    assert response.status_code == 200
    rolls = await _select_rolls(db_session, gacha_set.id)
    assert [roll.is_free_draw for roll in rolls].count(True) == 2
    assert [roll.is_free_draw for roll in rolls].count(False) == 3
    assert [roll.roll_number for roll in rolls] == [1, 2, 3, 4, 5]


async def test_roll_with_haipos_reports_points_only_for_paid_rolls(
    client,
    db_session,
    test_user_token,
    test_project,
    test_target,
    test_file: File,
):
    gacha_set = await _create_active_gacha(
        db_session, test_project.id, test_file.id, free_roll_count=2
    )

    response = await _request_roll(
        client,
        test_user_token,
        test_project.id,
        gacha_set.id,
        test_target.id,
        {"pt": 3, "haipos": True},
    )

    assert response.status_code == 200
    body = response.json()
    assert body["total_rolls"] == 5
    assert body["pt_spent"] == 3


async def test_roll_with_haipos_records_spent_points_only_on_paid_rolls(
    client,
    db_session,
    test_user_token,
    test_project,
    test_target,
    test_file: File,
):
    gacha_set = await _create_active_gacha(
        db_session, test_project.id, test_file.id, free_roll_count=2
    )

    response = await _request_roll(
        client,
        test_user_token,
        test_project.id,
        gacha_set.id,
        test_target.id,
        {"pt": 3, "haipos": True},
    )

    assert response.status_code == 200
    rolls = await _select_rolls(db_session, gacha_set.id)
    assert [roll.pt_spent for roll in rolls] == [1, 1, 1, 0, 0]


async def test_roll_with_haipos_unavailable_returns_error(
    client,
    db_session,
    test_user_token,
    test_project,
    test_target,
    test_file: File,
):
    gacha_set = await _create_active_gacha(
        db_session, test_project.id, test_file.id, free_roll_count=0
    )

    response = await _request_roll(
        client,
        test_user_token,
        test_project.id,
        gacha_set.id,
        test_target.id,
        {"count": 1, "haipos": True},
    )

    assert response.status_code == 400


async def test_roll_with_haipos_unavailable_records_no_rolls_or_draws(
    client,
    db_session,
    test_user_token,
    test_project,
    test_target,
    test_file: File,
):
    gacha_set = await _create_active_gacha(
        db_session, test_project.id, test_file.id, free_roll_count=0
    )

    response = await _request_roll(
        client,
        test_user_token,
        test_project.id,
        gacha_set.id,
        test_target.id,
        {"count": 1, "haipos": True},
    )

    assert response.status_code == 400
    rolls = await _select_rolls(db_session, gacha_set.id)
    draws = await db_session.execute(select(GachaDraw))
    assert rolls == []
    assert list(draws.scalars()) == []


async def test_roll_with_haipos_free_rolls_count_toward_pity(
    client,
    db_session,
    test_user_token,
    test_project,
    test_target,
    test_file: File,
):
    """「無料の回も含める」ガチャでは、配ポスの無料分も天井の累計に入る。"""
    gacha_set = await _create_active_gacha(
        db_session,
        test_project.id,
        test_file.id,
        free_roll_count=3,
        pity_count=5,
        pity_counts_free=True,
    )

    response = await _request_roll(
        client,
        test_user_token,
        test_project.id,
        gacha_set.id,
        test_target.id,
        {"pt": 2, "haipos": True},
    )

    assert response.status_code == 200
    assert response.json()["is_pity"] is True


async def test_roll_rejects_null_haipos(
    client,
    db_session,
    test_user_token,
    test_project,
    test_target,
    test_file: File,
):
    gacha_set = await _create_active_gacha(
        db_session, test_project.id, test_file.id, free_roll_count=2
    )

    response = await _request_roll(
        client,
        test_user_token,
        test_project.id,
        gacha_set.id,
        test_target.id,
        {"count": 1, "haipos": None},
    )

    assert response.status_code == 422
