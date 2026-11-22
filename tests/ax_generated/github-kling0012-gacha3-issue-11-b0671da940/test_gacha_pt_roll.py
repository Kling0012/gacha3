from sqlalchemy import select

from app.models.gacha import GachaRoll


def _roll_url(project_id: int, gacha_set_id: int, *, test_mode: bool = False) -> str:
    endpoint = "test-roll" if test_mode else "roll"
    return f"/api/projects/{project_id}/gacha-sets/{gacha_set_id}/{endpoint}?detail=rolls"


async def test_roll_with_count_without_pt_keeps_existing_rolls(
    client,
    test_user_token,
    test_project,
    test_gacha_set_with_prizes,
    test_target,
):
    response = await client.post(
        _roll_url(test_project.id, test_gacha_set_with_prizes.id),
        json={"target_id": test_target.id, "count": 3},
        headers={"Authorization": f"Bearer {test_user_token}"},
    )

    assert response.status_code == 200
    data = response.json()
    assert data["total_rolls"] == 3
    assert len(data["results"]) == 3


async def test_roll_without_pt_reports_zero_spent_points(
    client,
    test_user_token,
    test_project,
    test_gacha_set_with_prizes,
    test_target,
):
    response = await client.post(
        _roll_url(test_project.id, test_gacha_set_with_prizes.id),
        json={"target_id": test_target.id, "count": 3},
        headers={"Authorization": f"Bearer {test_user_token}"},
    )

    assert response.status_code == 200
    assert response.json()["pt_spent"] == 0


async def test_roll_with_pt_converts_points_to_roll_count(
    client,
    test_user_token,
    test_project,
    test_gacha_set_with_prizes,
    test_target,
):
    response = await client.post(
        _roll_url(test_project.id, test_gacha_set_with_prizes.id),
        json={"target_id": test_target.id, "pt": 10},
        headers={"Authorization": f"Bearer {test_user_token}"},
    )

    assert response.status_code == 200
    data = response.json()
    assert data["total_rolls"] == 10
    assert len(data["results"]) == 10


async def test_roll_with_pt_reports_spent_points(
    client,
    test_user_token,
    test_project,
    test_gacha_set_with_prizes,
    test_target,
):
    response = await client.post(
        _roll_url(test_project.id, test_gacha_set_with_prizes.id),
        json={"target_id": test_target.id, "pt": 10},
        headers={"Authorization": f"Bearer {test_user_token}"},
    )

    assert response.status_code == 200
    assert response.json()["pt_spent"] == 10


async def test_roll_with_pt_records_spent_point_on_each_draw(
    client,
    db_session,
    test_user_token,
    test_project,
    test_gacha_set_with_prizes,
    test_target,
):
    response = await client.post(
        _roll_url(test_project.id, test_gacha_set_with_prizes.id),
        json={"target_id": test_target.id, "pt": 3},
        headers={"Authorization": f"Bearer {test_user_token}"},
    )

    assert response.status_code == 200
    result = await db_session.execute(
        select(GachaRoll).where(GachaRoll.gacha_set_id == test_gacha_set_with_prizes.id)
    )
    rolls = list(result.scalars())
    assert len(rolls) == 3
    assert [roll.pt_spent for roll in rolls] == [1, 1, 1]


async def test_test_roll_with_pt_converts_points_without_recording_draws(
    client,
    db_session,
    test_user_token,
    test_project,
    test_gacha_set_with_prizes,
    test_target,
):
    response = await client.post(
        _roll_url(test_project.id, test_gacha_set_with_prizes.id, test_mode=True),
        json={"target_id": test_target.id, "pt": 3},
        headers={"Authorization": f"Bearer {test_user_token}"},
    )

    assert response.status_code == 200
    data = response.json()
    assert data["total_rolls"] == 3
    assert data["pt_spent"] == 3
    result = await db_session.execute(select(GachaRoll))
    assert list(result.scalars()) == []


async def test_roll_rejects_zero_pt(
    client,
    test_user_token,
    test_project,
    test_gacha_set_with_prizes,
    test_target,
):
    response = await client.post(
        _roll_url(test_project.id, test_gacha_set_with_prizes.id),
        json={"target_id": test_target.id, "count": 1, "pt": 0},
        headers={"Authorization": f"Bearer {test_user_token}"},
    )

    assert response.status_code == 422


async def test_roll_rejects_non_integer_pt(
    client,
    test_user_token,
    test_project,
    test_gacha_set_with_prizes,
    test_target,
):
    response = await client.post(
        _roll_url(test_project.id, test_gacha_set_with_prizes.id),
        json={"target_id": test_target.id, "pt": 1.5},
        headers={"Authorization": f"Bearer {test_user_token}"},
    )

    assert response.status_code == 422


async def test_roll_accepts_pt_over_1000_rolls(  # 2026-11-22 上限 1000 を外した
    client,
    test_user_token,
    test_project,
    test_gacha_set_with_prizes,
    test_target,
):
    response = await client.post(
        _roll_url(test_project.id, test_gacha_set_with_prizes.id),
        json={"target_id": test_target.id, "pt": 1001},
        headers={"Authorization": f"Bearer {test_user_token}"},
    )

    assert response.status_code == 200, response.text
    assert response.json()["total_rolls"] == 1001
