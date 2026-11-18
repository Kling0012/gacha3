import pytest


CREATE_URL = "/api/projects/{project_id}/gacha-sets"
UPDATE_URL = "/api/projects/{project_id}/gacha-sets/{gacha_set_id}"


def _bundle(rolls, pt):
    return {"rolls": rolls, "pt": pt}


@pytest.mark.asyncio
async def test_create_accepts_bundle_with_minimum_rolls_and_pt(
    client,
    test_user_token,
    test_project,
):
    response = await client.post(
        CREATE_URL.format(project_id=test_project.id),
        json={
            "name": "example-gacha",
            "pt_per_roll": 1,
            "bundles": [_bundle(2, 1)],
        },
        headers={"Authorization": f"Bearer {test_user_token}"},
    )

    assert response.status_code == 201


@pytest.mark.asyncio
async def test_create_accepts_discounted_bundle_pt(
    client,
    test_user_token,
    test_project,
):
    response = await client.post(
        CREATE_URL.format(project_id=test_project.id),
        json={
            "name": "example-gacha",
            "pt_per_roll": 1,
            "bundles": [_bundle(10, 9)],
        },
        headers={"Authorization": f"Bearer {test_user_token}"},
    )

    assert response.status_code == 201


@pytest.mark.asyncio
async def test_create_rejects_bundle_with_single_roll(
    client,
    test_user_token,
    test_project,
):
    response = await client.post(
        CREATE_URL.format(project_id=test_project.id),
        json={
            "name": "example-gacha",
            "pt_per_roll": 1,
            "bundles": [_bundle(1, 1)],
        },
        headers={"Authorization": f"Bearer {test_user_token}"},
    )

    assert response.status_code == 422
    assert "bundles[0]" in response.json()["detail"]


@pytest.mark.asyncio
async def test_update_rejects_bundle_with_zero_rolls(
    client,
    test_user_token,
    test_project,
    test_gacha_set,
):
    response = await client.patch(
        UPDATE_URL.format(project_id=test_project.id, gacha_set_id=test_gacha_set.id),
        json={
            "pt_per_roll": 1,
            "bundles": [_bundle(0, 1)],
        },
        headers={"Authorization": f"Bearer {test_user_token}"},
    )

    assert response.status_code == 422
    assert "bundles[0]" in response.json()["detail"]


@pytest.mark.asyncio
async def test_create_rejects_bundle_with_zero_pt(
    client,
    test_user_token,
    test_project,
):
    response = await client.post(
        CREATE_URL.format(project_id=test_project.id),
        json={
            "name": "example-gacha",
            "pt_per_roll": 1,
            "bundles": [_bundle(2, 0)],
        },
        headers={"Authorization": f"Bearer {test_user_token}"},
    )

    assert response.status_code == 422
    assert "bundles[0]" in response.json()["detail"]


@pytest.mark.asyncio
async def test_update_rejects_bundle_pt_equal_to_single_roll_price(
    client,
    test_user_token,
    test_project,
    test_gacha_set,
):
    response = await client.patch(
        UPDATE_URL.format(project_id=test_project.id, gacha_set_id=test_gacha_set.id),
        json={
            "pt_per_roll": 1,
            "bundles": [_bundle(2, 2)],
        },
        headers={"Authorization": f"Bearer {test_user_token}"},
    )

    assert response.status_code == 422
    assert "bundles[0]" in response.json()["detail"]


@pytest.mark.asyncio
async def test_create_rejects_bundle_pt_over_single_roll_price(
    client,
    test_user_token,
    test_project,
):
    response = await client.post(
        CREATE_URL.format(project_id=test_project.id),
        json={
            "name": "example-gacha",
            "pt_per_roll": 1,
            "bundles": [_bundle(10, 11)],
        },
        headers={"Authorization": f"Bearer {test_user_token}"},
    )

    assert response.status_code == 422
    assert "bundles[0]" in response.json()["detail"]


@pytest.mark.asyncio
async def test_update_reports_index_of_second_invalid_bundle(
    client,
    test_user_token,
    test_project,
    test_gacha_set,
):
    response = await client.patch(
        UPDATE_URL.format(project_id=test_project.id, gacha_set_id=test_gacha_set.id),
        json={
            "pt_per_roll": 1,
            "bundles": [_bundle(2, 1), _bundle(1, 1)],
        },
        headers={"Authorization": f"Bearer {test_user_token}"},
    )

    assert response.status_code == 422
    assert "bundles[1]" in response.json()["detail"]


@pytest.mark.asyncio
async def test_create_requires_pt_per_roll_when_bundles_exist(
    client,
    test_user_token,
    test_project,
):
    response = await client.post(
        CREATE_URL.format(project_id=test_project.id),
        json={
            "name": "example-gacha",
            "bundles": [_bundle(2, 1)],
        },
        headers={"Authorization": f"Bearer {test_user_token}"},
    )

    assert response.status_code == 422
    assert "pt_per_roll" in response.json()["detail"]


@pytest.mark.asyncio
async def test_update_accepts_empty_bundles_without_pt_per_roll(
    client,
    test_user_token,
    test_project,
    test_gacha_set,
):
    response = await client.patch(
        UPDATE_URL.format(project_id=test_project.id, gacha_set_id=test_gacha_set.id),
        json={"bundles": []},
        headers={"Authorization": f"Bearer {test_user_token}"},
    )

    assert response.status_code == 200


@pytest.mark.asyncio
async def test_update_accepts_existing_correct_bundle(
    client,
    test_user_token,
    test_project,
    test_gacha_set,
):
    response = await client.patch(
        UPDATE_URL.format(project_id=test_project.id, gacha_set_id=test_gacha_set.id),
        json={
            "pt_per_roll": 10,
            "bundles": [_bundle(2, 19)],
        },
        headers={"Authorization": f"Bearer {test_user_token}"},
    )

    assert response.status_code == 200
