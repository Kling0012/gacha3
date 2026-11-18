"""HTTP contract for one-time cumulative pull milestone rewards."""

from httpx import AsyncClient
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.distribution import Distribution
from app.models.file import File
from app.models.project import Project
from app.models.target import Target


def _auth(token: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {token}"}


async def _create_milestone_set(
    client: AsyncClient,
    token: str,
    project_id: int,
    reward_file_id: int,
    *,
    enabled: bool = True,
    count: int = 3,
) -> dict:
    response = await client.post(
        f"/api/projects/{project_id}/gacha-sets",
        json={
            "name": "Milestone Gacha",
            "draw_mode": "repeatable",
            "probability_mode": "weight",
            "pity_enabled": False,
            "pity_count": None,
            "milestone_enabled": enabled,
            "milestone_count": count if enabled else None,
            "milestone_reward_file_id": reward_file_id,
        },
        headers=_auth(token),
    )
    assert response.status_code == 201
    return response.json()


async def _add_lose_prize(
    client: AsyncClient,
    token: str,
    project_id: int,
    gacha_set_id: int,
) -> None:
    response = await client.post(
        f"/api/projects/{project_id}/gacha-sets/{gacha_set_id}/prizes",
        json={"name": "Lose", "weight": 1, "is_lose": True, "file_id": None},
        headers=_auth(token),
    )
    assert response.status_code == 201


async def _activate_and_roll(
    client: AsyncClient,
    token: str,
    project_id: int,
    gacha_set_id: int,
    target_id: int,
    *,
    count: int,
) -> dict:
    activate = await client.post(
        f"/api/projects/{project_id}/gacha-sets/{gacha_set_id}/activate",
        headers=_auth(token),
    )
    assert activate.status_code == 200
    response = await client.post(
        f"/api/projects/{project_id}/gacha-sets/{gacha_set_id}/roll",
        json={"target_id": target_id, "count": count},
        headers=_auth(token),
    )
    assert response.status_code == 200
    return response.json()


async def test_create_gacha_set_returns_milestone_configuration(
    client: AsyncClient,
    test_user_token: str,
    test_project: Project,
    test_file: File,
) -> None:
    response = await _create_milestone_set(
        client, test_user_token, test_project.id, test_file.id, count=7
    )

    assert response["milestone_enabled"] is True
    assert response["milestone_count"] == 7
    assert response["milestone_reward_file_id"] == test_file.id


async def test_create_gacha_set_rejects_zero_milestone_count(
    client: AsyncClient,
    test_user_token: str,
    test_project: Project,
    test_file: File,
) -> None:
    response = await client.post(
        f"/api/projects/{test_project.id}/gacha-sets",
        json={
            "name": "Invalid Milestone",
            "draw_mode": "repeatable",
            "probability_mode": "weight",
            "pity_enabled": False,
            "pity_count": None,
            "milestone_enabled": True,
            "milestone_count": 0,
            "milestone_reward_file_id": test_file.id,
        },
        headers=_auth(test_user_token),
    )

    assert response.status_code == 422


async def test_create_gacha_set_requires_milestone_reward(
    client: AsyncClient,
    test_user_token: str,
    test_project: Project,
) -> None:
    response = await client.post(
        f"/api/projects/{test_project.id}/gacha-sets",
        json={
            "name": "Missing Reward",
            "draw_mode": "repeatable",
            "probability_mode": "weight",
            "pity_enabled": False,
            "pity_count": None,
            "milestone_enabled": True,
            "milestone_count": 5,
            "milestone_reward_file_id": None,
        },
        headers=_auth(test_user_token),
    )

    assert response.status_code == 422


async def test_roll_grants_milestone_reward_when_count_first_reaches_threshold(
    client: AsyncClient,
    test_user_token: str,
    test_project: Project,
    test_target: Target,
    test_file: File,
) -> None:
    gacha_set = await _create_milestone_set(
        client, test_user_token, test_project.id, test_file.id, count=3
    )
    await _add_lose_prize(
        client, test_user_token, test_project.id, gacha_set["id"]
    )

    result = await _activate_and_roll(
        client,
        test_user_token,
        test_project.id,
        gacha_set["id"],
        test_target.id,
        count=3,
    )

    milestone_results = [item for item in result["results"] if item["is_milestone"]]
    assert len(milestone_results) == 1
    assert milestone_results[0]["file_id"] == test_file.id
    assert result["milestone_file_ids"] == [test_file.id]


async def test_roll_does_not_grant_milestone_before_threshold(
    client: AsyncClient,
    test_user_token: str,
    test_project: Project,
    test_target: Target,
    test_file: File,
) -> None:
    gacha_set = await _create_milestone_set(
        client, test_user_token, test_project.id, test_file.id, count=3
    )
    await _add_lose_prize(
        client, test_user_token, test_project.id, gacha_set["id"]
    )

    result = await _activate_and_roll(
        client,
        test_user_token,
        test_project.id,
        gacha_set["id"],
        test_target.id,
        count=2,
    )

    assert result["results"]
    assert all(item["is_milestone"] is False for item in result["results"])
    assert result["milestone_file_ids"] == []


async def test_roll_grants_milestone_across_separate_pull_requests_once(
    client: AsyncClient,
    test_user_token: str,
    test_project: Project,
    test_target: Target,
    test_file: File,
) -> None:
    gacha_set = await _create_milestone_set(
        client, test_user_token, test_project.id, test_file.id, count=3
    )
    await _add_lose_prize(
        client, test_user_token, test_project.id, gacha_set["id"]
    )
    url = f"/api/projects/{test_project.id}/gacha-sets/{gacha_set['id']}/roll"
    headers = _auth(test_user_token)
    await client.post(
        f"/api/projects/{test_project.id}/gacha-sets/{gacha_set['id']}/activate",
        headers=headers,
    )

    before = (
        await client.post(
            url,
            json={"target_id": test_target.id, "count": 2},
            headers=headers,
        )
    ).json()
    crossing = (
        await client.post(
            url,
            json={"target_id": test_target.id, "count": 1},
            headers=headers,
        )
    ).json()
    after = (
        await client.post(
            url,
            json={"target_id": test_target.id, "count": 1},
            headers=headers,
        )
    ).json()

    assert before["milestone_file_ids"] == []
    assert crossing["milestone_file_ids"] == [test_file.id]
    assert after["milestone_file_ids"] == []


async def test_roll_grants_milestone_independently_per_target(
    client: AsyncClient,
    test_user_token: str,
    test_project: Project,
    test_target: Target,
    test_target2: Target,
    test_file: File,
) -> None:
    gacha_set = await _create_milestone_set(
        client, test_user_token, test_project.id, test_file.id, count=1
    )
    await _add_lose_prize(
        client, test_user_token, test_project.id, gacha_set["id"]
    )

    first = await _activate_and_roll(
        client,
        test_user_token,
        test_project.id,
        gacha_set["id"],
        test_target.id,
        count=1,
    )
    second = await _activate_and_roll(
        client,
        test_user_token,
        test_project.id,
        gacha_set["id"],
        test_target2.id,
        count=1,
    )

    assert [item["is_milestone"] for item in first["results"]] == [True]
    assert [item["is_milestone"] for item in second["results"]] == [True]
    assert first["milestone_file_ids"] == [test_file.id]
    assert second["milestone_file_ids"] == [test_file.id]


async def test_roll_adds_milestone_reward_to_target_distribution(
    client: AsyncClient,
    db_session: AsyncSession,
    test_user_token: str,
    test_project: Project,
    test_target: Target,
    test_file: File,
) -> None:
    gacha_set = await _create_milestone_set(
        client, test_user_token, test_project.id, test_file.id, count=1
    )
    await _add_lose_prize(
        client, test_user_token, test_project.id, gacha_set["id"]
    )

    result = await _activate_and_roll(
        client,
        test_user_token,
        test_project.id,
        gacha_set["id"],
        test_target.id,
        count=1,
    )

    distribution = (
        await db_session.execute(
            select(Distribution).where(Distribution.target_id == test_target.id)
        )
    ).scalar_one()
    assert result["milestone_file_ids"] == [test_file.id]
    assert distribution.file_ids == [test_file.id]


async def test_disabled_milestone_does_not_change_repeatable_roll(
    client: AsyncClient,
    test_user_token: str,
    test_project: Project,
    test_target: Target,
    test_file: File,
) -> None:
    gacha_set = await _create_milestone_set(
        client,
        test_user_token,
        test_project.id,
        test_file.id,
        enabled=False,
        count=3,
    )
    await _add_lose_prize(
        client, test_user_token, test_project.id, gacha_set["id"]
    )

    result = await _activate_and_roll(
        client,
        test_user_token,
        test_project.id,
        gacha_set["id"],
        test_target.id,
        count=3,
    )

    assert result["milestone_enabled"] is False
    assert result["milestone_file_ids"] == []
    assert len(result["results"]) == 3
    assert all(item["is_milestone"] is False for item in result["results"])


async def test_pity_trigger_keeps_existing_result_when_milestone_disabled(
    client: AsyncClient,
    test_user_token: str,
    test_project: Project,
    test_target: Target,
    test_file: File,
) -> None:
    response = await client.post(
        f"/api/projects/{test_project.id}/gacha-sets",
        json={
            "name": "Existing Pity",
            "draw_mode": "repeatable",
            "probability_mode": "weight",
            "pity_enabled": True,
            "pity_count": 1,
            "milestone_enabled": False,
            "milestone_count": None,
            "milestone_reward_file_id": None,
        },
        headers=_auth(test_user_token),
    )
    assert response.status_code == 201
    gacha_set = response.json()
    await _add_lose_prize(
        client, test_user_token, test_project.id, gacha_set["id"]
    )
    prize = await client.post(
        f"/api/projects/{test_project.id}/gacha-sets/{gacha_set['id']}/prizes",
        json={
            "name": "Pity Prize",
            "weight": 1,
            "is_lose": False,
            "file_id": test_file.id,
        },
        headers=_auth(test_user_token),
    )
    assert prize.status_code == 201

    result = await _activate_and_roll(
        client,
        test_user_token,
        test_project.id,
        gacha_set["id"],
        test_target.id,
        count=1,
    )

    assert result["is_pity"] is True
    assert result["milestone_file_ids"] == []
    assert sum(item["is_pity"] for item in result["results"]) == 1
    assert any(
        item["file_id"] == test_file.id and item["is_pity"]
        for item in result["results"]
    )
