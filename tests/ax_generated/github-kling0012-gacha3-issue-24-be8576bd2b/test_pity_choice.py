from typing import Any

import pytest
from httpx import AsyncClient
from sqlalchemy import select, text
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.distribution import Distribution
from app.models.file import File
from app.models.gacha import GachaPrize, GachaSet, GachaSetStatus


BASE_PATH = "/api/projects/{project_id}/gacha-sets/{gacha_set_id}"


async def _create_pity_grant(
    db_session: AsyncSession,
    gacha_set_id: int,
    target_id: int,
    gacha_prize_id: int,
    status: str = "pending",
) -> int:
    await db_session.execute(
        text(
            """
            CREATE TABLE IF NOT EXISTS gacha_pity_grants (
                id INTEGER PRIMARY KEY,
                gacha_set_id INTEGER NOT NULL,
                target_id INTEGER NOT NULL,
                gacha_prize_id INTEGER NOT NULL,
                status VARCHAR(20) NOT NULL DEFAULT 'pending',
                granted_at TIMESTAMP NULL,
                created_at TIMESTAMP NULL
            )
            """
        )
    )
    await db_session.execute(
        text(
            """
            INSERT INTO gacha_pity_grants
                (gacha_set_id, target_id, gacha_prize_id, status)
            VALUES
                (:gacha_set_id, :target_id, :gacha_prize_id, :status)
            """
        ),
        {
            "gacha_set_id": gacha_set_id,
            "target_id": target_id,
            "gacha_prize_id": gacha_prize_id,
            "status": status,
        },
    )
    await db_session.commit()
    return await db_session.scalar(
        text("SELECT id FROM gacha_pity_grants ORDER BY id DESC LIMIT 1")
    )


def _grant_path(
    project_id: int,
    gacha_set_id: int,
    grant_id: int,
    suffix: str = "choose",
) -> str:
    return (
        f"{BASE_PATH.format(project_id=project_id, gacha_set_id=gacha_set_id)}"
        f"/pity-grants/{grant_id}/{suffix}"
    )


async def _pending_grants(
    client: AsyncClient,
    token: str,
    project_id: int,
    gacha_set_id: int,
) -> Any:
    response = await client.get(
        f"{BASE_PATH.format(project_id=project_id, gacha_set_id=gacha_set_id)}/pity-grants",
        params={"status": "pending"},
        headers={"Authorization": f"Bearer {token}"},
    )
    assert response.status_code == 200
    return response.json()


async def _choice_pity_setup(
    db_session: AsyncSession,
    project_id: int,
    uploaded_by: int,
    stock_quantity: int = 1,
) -> tuple[GachaSet, GachaPrize]:
    gacha_set = GachaSet(
        project_id=project_id,
        name="choice pity set",
        draw_mode="repeatable",
        status=GachaSetStatus.ACTIVE.value,
        pity_enabled=True,
        pity_rules=[
            {
                "type": "total_count",
                "index": 0,
                "n": 10,
                "reward": "choice",
            }
        ],
    )
    prize_file = File(
        project_id=project_id,
        filename="choice-prize.bin",
        original_name="choice-prize.bin",
        file_path="/tmp/choice-prize.bin",
        file_size=1,
        mime_type="application/octet-stream",
        uploaded_by=uploaded_by,
        stock_quantity=stock_quantity,
    )
    lose_file = File(
        project_id=project_id,
        filename="lose.bin",
        original_name="lose.bin",
        file_path="/tmp/lose.bin",
        file_size=1,
        mime_type="application/octet-stream",
        uploaded_by=uploaded_by,
    )
    db_session.add_all([gacha_set, prize_file, lose_file])
    await db_session.flush()
    choice_prize = GachaPrize(
        gacha_set_id=gacha_set.id,
        file_id=prize_file.id,
        name="choice prize",
        weight=1,
        is_lose=False,
    )
    lose_prize = GachaPrize(
        gacha_set_id=gacha_set.id,
        name="lose",
        weight=1,
        is_lose=True,
    )
    db_session.add_all([choice_prize, lose_prize])
    await db_session.commit()
    await db_session.refresh(choice_prize)
    await db_session.refresh(gacha_set)
    return gacha_set, choice_prize


@pytest.mark.asyncio
async def test_choice_total_count_pity_is_chosen_into_listener_distribution(
    client: AsyncClient,
    db_session: AsyncSession,
    test_user_token: str,
    test_user,
    test_project,
    test_target,
    monkeypatch,
) -> None:
    gacha_set, choice_prize = await _choice_pity_setup(
        db_session,
        test_project.id,
        test_user.id,
    )

    def select_lose_prize(available_prizes, _probabilities):
        return next(prize for prize in available_prizes if prize.is_lose)

    monkeypatch.setattr(
        "app.services.gacha_engine.weighted_random_select",
        select_lose_prize,
    )
    # 2026-11-22 軽量化で抽選はまとめて引く関数を通るので、そちらも同じく「必ずハズレ」にする
    monkeypatch.setattr(
        "app.services.gacha_engine.weighted_random_select_many",
        lambda available_prizes, _probabilities, k: [select_lose_prize(available_prizes, _probabilities)] * k,
    )
    roll_response = await client.post(
        f"{BASE_PATH.format(project_id=test_project.id, gacha_set_id=gacha_set.id)}/roll?detail=rolls",
        json={"target_id": test_target.id, "count": 10},
        headers={"Authorization": f"Bearer {test_user_token}"},
    )
    assert roll_response.status_code == 200
    roll_data = roll_response.json()
    assert roll_data["pity_pending"] == 1
    assert all(not item["is_pity"] for item in roll_data["results"])

    grants = await _pending_grants(
        client,
        test_user_token,
        test_project.id,
        gacha_set.id,
    )
    assert grants["total"] == 1
    grant = grants["items"][0]
    assert grant["gacha_prize_id"] == choice_prize.id

    choose_response = await client.post(
        _grant_path(test_project.id, gacha_set.id, grant["id"]),
        json={"prize_id": choice_prize.id},
        headers={"Authorization": f"Bearer {test_user_token}"},
    )
    assert choose_response.status_code == 200
    assert choose_response.json()["status"] == "granted"

    await db_session.refresh(choice_prize)
    distribution = await db_session.scalar(
        select(Distribution).where(
            Distribution.target_id == test_target.id,
            Distribution.gacha_set_id == gacha_set.id,
        )
    )
    assert distribution is not None
    assert choice_prize.file_id in distribution.file_ids


@pytest.mark.asyncio
async def test_list_pending_pity_grants_requires_project_owner(
    client: AsyncClient,
    db_session: AsyncSession,
    test_other_user_token: str,
    test_project,
    test_gacha_set,
    test_target,
    test_gacha_prize,
) -> None:
    await _create_pity_grant(
        db_session,
        test_gacha_set.id,
        test_target.id,
        test_gacha_prize.id,
    )
    response = await client.get(
        f"{BASE_PATH.format(project_id=test_project.id, gacha_set_id=test_gacha_set.id)}/pity-grants",
        params={"status": "pending"},
        headers={"Authorization": f"Bearer {test_other_user_token}"},
    )
    assert response.status_code == 403


@pytest.mark.asyncio
async def test_choose_pity_grant_requires_project_owner(
    client: AsyncClient,
    db_session: AsyncSession,
    test_other_user_token: str,
    test_project,
    test_gacha_set,
    test_target,
    test_gacha_prize,
) -> None:
    grant_id = await _create_pity_grant(
        db_session,
        test_gacha_set.id,
        test_target.id,
        test_gacha_prize.id,
    )
    response = await client.post(
        _grant_path(test_project.id, test_gacha_set.id, grant_id),
        json={"prize_id": test_gacha_prize.id},
        headers={"Authorization": f"Bearer {test_other_user_token}"},
    )
    assert response.status_code == 403


@pytest.mark.asyncio
async def test_choose_out_of_stock_prize_returns_422(
    client: AsyncClient,
    db_session: AsyncSession,
    test_user_token: str,
    test_user,
    test_project,
    test_target,
) -> None:
    gacha_set, choice_prize = await _choice_pity_setup(
        db_session,
        test_project.id,
        test_user.id,
        stock_quantity=0,
    )
    grant_id = await _create_pity_grant(
        db_session,
        gacha_set.id,
        test_target.id,
        choice_prize.id,
    )
    response = await client.post(
        _grant_path(test_project.id, gacha_set.id, grant_id),
        json={"prize_id": choice_prize.id},
        headers={"Authorization": f"Bearer {test_user_token}"},
    )
    assert response.status_code == 422


@pytest.mark.asyncio
async def test_choose_nonexistent_prize_returns_422(
    client: AsyncClient,
    db_session: AsyncSession,
    test_user_token: str,
    test_project,
    test_gacha_set,
    test_target,
    test_gacha_prize,
) -> None:
    grant_id = await _create_pity_grant(
        db_session,
        test_gacha_set.id,
        test_target.id,
        test_gacha_prize.id,
    )
    response = await client.post(
        _grant_path(test_project.id, test_gacha_set.id, grant_id),
        json={"prize_id": 2147480000},
        headers={"Authorization": f"Bearer {test_user_token}"},
    )
    assert response.status_code == 422


@pytest.mark.asyncio
async def test_choose_prize_from_another_gacha_set_returns_422(
    client: AsyncClient,
    db_session: AsyncSession,
    test_user_token: str,
    test_user,
    test_project,
    test_target,
) -> None:
    requested_set, _ = await _choice_pity_setup(
        db_session,
        test_project.id,
        test_user.id,
    )
    other_set, foreign_prize = await _choice_pity_setup(
        db_session,
        test_project.id,
        test_user.id,
    )
    grant_id = await _create_pity_grant(
        db_session,
        requested_set.id,
        test_target.id,
        foreign_prize.id,
    )
    response = await client.post(
        _grant_path(test_project.id, requested_set.id, grant_id),
        json={"prize_id": foreign_prize.id},
        headers={"Authorization": f"Bearer {test_user_token}"},
    )
    assert response.status_code == 422


@pytest.mark.asyncio
async def test_choose_prize_from_another_project_returns_422(
    client: AsyncClient,
    db_session: AsyncSession,
    test_user_token: str,
    test_user,
    test_other_user,
    test_project,
    test_other_project,
    test_target,
) -> None:
    requested_set, _ = await _choice_pity_setup(
        db_session,
        test_project.id,
        test_user.id,
    )
    foreign_file = File(
        project_id=test_other_project.id,
        filename="foreign-project.bin",
        original_name="foreign-project.bin",
        file_path="/tmp/foreign-project.bin",
        file_size=1,
        mime_type="application/octet-stream",
        uploaded_by=test_other_user.id,
        stock_quantity=1,
    )
    # file_id を採番してから景品を作る（前は None のまま作られ、ファイル未設定の仮置き景品として通っていた）
    db_session.add(foreign_file)
    await db_session.flush()
    foreign_prize = GachaPrize(
        gacha_set_id=requested_set.id,
        file_id=foreign_file.id,
        name="foreign project prize",
        weight=1,
        is_lose=False,
    )
    db_session.add(foreign_prize)
    await db_session.commit()
    await db_session.refresh(foreign_prize)
    assert foreign_prize.file_id is not None
    grant_id = await _create_pity_grant(
        db_session,
        requested_set.id,
        test_target.id,
        foreign_prize.id,
    )
    response = await client.post(
        _grant_path(test_project.id, requested_set.id, grant_id),
        json={"prize_id": foreign_prize.id},
        headers={"Authorization": f"Bearer {test_user_token}"},
    )
    assert response.status_code == 422


@pytest.mark.asyncio
async def test_repeat_choose_returns_409(
    client: AsyncClient,
    db_session: AsyncSession,
    test_user_token: str,
    test_user,
    test_project,
    test_target,
) -> None:
    gacha_set, choice_prize = await _choice_pity_setup(
        db_session,
        test_project.id,
        test_user.id,
    )
    grant_id = await _create_pity_grant(
        db_session,
        gacha_set.id,
        test_target.id,
        choice_prize.id,
    )
    choose_path = _grant_path(test_project.id, gacha_set.id, grant_id)
    headers = {"Authorization": f"Bearer {test_user_token}"}
    first_response = await client.post(
        choose_path,
        json={"prize_id": choice_prize.id},
        headers=headers,
    )
    assert first_response.status_code == 200
    second_response = await client.post(
        choose_path,
        json={"prize_id": choice_prize.id},
        headers=headers,
    )
    assert second_response.status_code == 409


@pytest.mark.asyncio
async def test_chosen_choice_prize_decreases_stock(
    client: AsyncClient,
    db_session: AsyncSession,
    test_user_token: str,
    test_user,
    test_project,
    test_target,
) -> None:
    gacha_set, choice_prize = await _choice_pity_setup(
        db_session,
        test_project.id,
        test_user.id,
    )
    grant_id = await _create_pity_grant(
        db_session,
        gacha_set.id,
        test_target.id,
        choice_prize.id,
    )
    response = await client.post(
        _grant_path(test_project.id, gacha_set.id, grant_id),
        json={"prize_id": choice_prize.id},
        headers={"Authorization": f"Bearer {test_user_token}"},
    )
    assert response.status_code == 200
    await db_session.refresh(choice_prize)
    await db_session.refresh(choice_prize.file)
    assert choice_prize.file.stock_quantity == 0


@pytest.mark.asyncio
async def test_pending_list_excludes_granted_grant(
    client: AsyncClient,
    db_session: AsyncSession,
    test_user_token: str,
    test_project,
    test_gacha_set,
    test_target,
    test_gacha_prize,
) -> None:
    grant_id = await _create_pity_grant(
        db_session,
        test_gacha_set.id,
        test_target.id,
        test_gacha_prize.id,
    )
    response = await client.post(
        _grant_path(test_project.id, test_gacha_set.id, grant_id),
        json={"prize_id": test_gacha_prize.id},
        headers={"Authorization": f"Bearer {test_user_token}"},
    )
    assert response.status_code == 200
    grants = await _pending_grants(
        client,
        test_user_token,
        test_project.id,
        test_gacha_set.id,
    )
    assert grants["total"] == 0
    assert grants["items"] == []
