import pytest
from httpx import AsyncClient

from app.models.gacha import GachaSet
from app.models.project import Project
from app.models.target import Target


@pytest.mark.asyncio
async def test_roll_response_download_link_matches_target_listing(
    client: AsyncClient,
    test_user_token: str,
    test_project: Project,
    test_gacha_set_with_prizes: GachaSet,
    test_target: Target,
):
    roll_response = await client.post(
        f"/api/projects/{test_project.id}/gacha-sets/{test_gacha_set_with_prizes.id}/roll",
        json={"target_id": test_target.id, "count": 1},
        headers={"Authorization": f"Bearer {test_user_token}"},
    )

    assert roll_response.status_code == 200
    assert "dl_url" in roll_response.json()

    listing_response = await client.get(
        f"/api/projects/{test_project.id}/targets",
        headers={"Authorization": f"Bearer {test_user_token}"},
    )

    assert listing_response.status_code == 200
    listed_target = next(
        item
        for item in listing_response.json()["items"]
        if item["id"] == test_target.id
    )
    assert roll_response.json()["dl_url"] == listed_target["dl_url"]


@pytest.mark.asyncio
async def test_roll_response_download_link_is_null_for_test_roll(
    client: AsyncClient,
    test_user_token: str,
    test_project: Project,
    test_gacha_set_with_prizes: GachaSet,
    test_target: Target,
):
    response = await client.post(
        f"/api/projects/{test_project.id}/gacha-sets/{test_gacha_set_with_prizes.id}/test-roll",
        json={"target_id": test_target.id, "count": 1},
        headers={"Authorization": f"Bearer {test_user_token}"},
    )

    assert response.status_code == 200
    assert "dl_url" in response.json()
    assert response.json()["dl_url"] is None


@pytest.mark.asyncio
async def test_roll_response_download_link_is_null_for_archived_listener(
    client: AsyncClient,
    test_user_token: str,
    test_project: Project,
    test_gacha_set_with_prizes: GachaSet,
    test_archived_target: Target,
):
    response = await client.post(
        f"/api/projects/{test_project.id}/gacha-sets/{test_gacha_set_with_prizes.id}/roll",
        json={"target_id": test_archived_target.id, "count": 1},
        headers={"Authorization": f"Bearer {test_user_token}"},
    )

    assert response.status_code == 200
    assert "dl_url" in response.json()
    assert response.json()["dl_url"] is None
