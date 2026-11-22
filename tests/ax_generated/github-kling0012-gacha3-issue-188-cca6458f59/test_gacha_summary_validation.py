import pytest


pytestmark = pytest.mark.asyncio


async def test_gacha_summary_missing_gacha_set_id_returns_422_for_owner(
    client,
    test_user_token,
    test_project,
    test_target,
):
    response = await client.get(
        f"/api/projects/{test_project.id}/targets/{test_target.id}/gacha-summary",
        headers={"Authorization": f"Bearer {test_user_token}"},
    )

    assert response.status_code == 422
    assert response.json() == {"detail": "gacha_set_id を指定してください"}


async def test_gacha_summary_missing_gacha_set_id_returns_403_for_non_owner(
    client,
    test_other_user_token,
    test_project,
    test_target,
):
    response = await client.get(
        f"/api/projects/{test_project.id}/targets/{test_target.id}/gacha-summary",
        headers={"Authorization": f"Bearer {test_other_user_token}"},
    )

    assert response.status_code == 403
