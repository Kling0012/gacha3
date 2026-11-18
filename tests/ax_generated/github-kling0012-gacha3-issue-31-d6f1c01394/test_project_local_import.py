import pytest
from decimal import Decimal
from httpx import AsyncClient
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.file import File
from app.models.gacha import GachaPrize, GachaRoll, GachaSet, GachaSetStatus
from app.models.prize_tag import PrizeTag
from app.models.project import Project
from app.models.target import Target
from app.models.user import User


def local_project_payload() -> dict:
    return {
        "format": "gacha3-local",
        "version": 1,
        "project": {
            "name": "Imported Project",
            "description": "Locally configured project",
            "is_public": False,
            "allow_search": False,
        },
        "tags": [
            {
                "local_id": "tag-1",
                "name": "SSR",
                "color": "#FFAA00",
                "probability": 12.5,
                "sort_order": 3,
            }
        ],
        "listeners": [
            {"local_id": "listener-1", "name": "Listener One"},
            {"local_id": "listener-2", "name": "Listener Two"},
        ],
        "gachas": [
            {
                "local_id": "gacha-1",
                "name": "Imported Gacha",
                "description": "Draft gacha",
                "draw_mode": "exhaustible_set",
                "probability_mode": "fixed",
                "pity_enabled": True,
                "pity_count": 10,
                "point_ceiling_enabled": True,
                "point_ceiling_count": 300,
                "prizes": [
                    {
                        "local_id": "prize-1",
                        "tag_local_id": "tag-1",
                        "name": "Text Prize",
                        "description": "Prize without a file",
                        "weight": 20,
                        "is_lose": False,
                        "lose_message": None,
                        "point_value": 100,
                    },
                    {
                        "local_id": "prize-2",
                        "tag_local_id": None,
                        "name": "Miss",
                        "description": None,
                        "weight": 5,
                        "is_lose": True,
                        "lose_message": "No prize",
                        "point_value": 0,
                    },
                ],
            }
        ],
    }


async def import_local_project(
    client: AsyncClient,
    token: str,
    payload: dict | None = None,
):
    return await client.post(
        "/api/projects/import/local",
        json=payload or local_project_payload(),
        headers={"Authorization": f"Bearer {token}"},
    )


@pytest.mark.asyncio
async def test_import_local_project_returns_201_and_local_id_mappings(
    client: AsyncClient,
    test_user_token: str,
):
    response = await import_local_project(client, test_user_token)

    assert response.status_code == 201
    body = response.json()
    assert isinstance(body["project_id"], int)
    assert set(body) == {"project_id", "id_mappings"}
    assert set(body["id_mappings"]) == {"tags", "listeners", "gachas", "prizes"}
    assert set(body["id_mappings"]["tags"]) == {"tag-1"}
    assert set(body["id_mappings"]["listeners"]) == {"listener-1", "listener-2"}
    assert set(body["id_mappings"]["gachas"]) == {"gacha-1"}
    assert set(body["id_mappings"]["prizes"]) == {"prize-1", "prize-2"}
    for mapping in body["id_mappings"].values():
        assert all(isinstance(real_id, int) for real_id in mapping.values())


@pytest.mark.asyncio
async def test_import_local_project_creates_project_with_local_settings(
    client: AsyncClient,
    db_session: AsyncSession,
    test_user: User,
    test_user_token: str,
):
    response = await import_local_project(client, test_user_token)
    project_id = response.json()["project_id"]

    project = await db_session.get(Project, project_id)

    assert project is not None
    assert project.name == "Imported Project"
    assert project.description == "Locally configured project"
    assert project.is_public is False
    assert project.allow_search is False
    assert project.created_by == test_user.id


@pytest.mark.asyncio
async def test_import_local_project_creates_tags_with_local_settings(
    client: AsyncClient,
    db_session: AsyncSession,
    test_user_token: str,
):
    response = await import_local_project(client, test_user_token)
    body = response.json()

    tag = await db_session.get(PrizeTag, body["id_mappings"]["tags"]["tag-1"])

    assert tag is not None
    assert tag.project_id == body["project_id"]
    assert tag.name == "SSR"
    assert tag.color == "#FFAA00"
    assert tag.probability == Decimal("12.5")
    assert tag.sort_order == 3


@pytest.mark.asyncio
async def test_import_local_project_creates_listeners_with_download_tokens(
    client: AsyncClient,
    db_session: AsyncSession,
    test_user_token: str,
):
    response = await import_local_project(client, test_user_token)
    body = response.json()

    listener = await db_session.get(
        Target,
        body["id_mappings"]["listeners"]["listener-1"],
    )

    assert listener is not None
    assert listener.project_id == body["project_id"]
    assert listener.name == "Listener One"
    assert listener.dl_token
    assert listener.is_archived is False
    assert listener.common_files in (None, [])


@pytest.mark.asyncio
async def test_import_local_project_creates_draft_gacha_with_point_and_pity_settings(
    client: AsyncClient,
    db_session: AsyncSession,
    test_user_token: str,
):
    response = await import_local_project(client, test_user_token)
    body = response.json()

    gacha = await db_session.get(
        GachaSet,
        body["id_mappings"]["gachas"]["gacha-1"],
    )

    assert gacha is not None
    assert gacha.project_id == body["project_id"]
    assert gacha.name == "Imported Gacha"
    assert gacha.description == "Draft gacha"
    assert gacha.draw_mode == "exhaustible_set"
    assert gacha.probability_mode == "fixed"
    assert gacha.status == GachaSetStatus.DRAFT.value
    assert gacha.pity_enabled is True
    assert gacha.pity_count == 10
    assert gacha.point_ceiling_enabled is True
    assert gacha.point_ceiling_count == 300


@pytest.mark.asyncio
async def test_import_local_project_creates_prizes_and_resolves_local_tag_reference(
    client: AsyncClient,
    db_session: AsyncSession,
    test_user_token: str,
):
    response = await import_local_project(client, test_user_token)
    body = response.json()

    prize = await db_session.get(
        GachaPrize,
        body["id_mappings"]["prizes"]["prize-1"],
    )
    lose_prize = await db_session.get(
        GachaPrize,
        body["id_mappings"]["prizes"]["prize-2"],
    )

    assert prize is not None
    assert prize.gacha_set_id == body["id_mappings"]["gachas"]["gacha-1"]
    assert prize.tag_id == body["id_mappings"]["tags"]["tag-1"]
    assert prize.name == "Text Prize"
    assert prize.description == "Prize without a file"
    assert prize.weight == 20
    assert prize.is_lose is False
    assert prize.point_value == 100
    assert prize.file_id is None
    assert lose_prize is not None
    assert lose_prize.tag_id is None
    assert lose_prize.is_lose is True
    assert lose_prize.lose_message == "No prize"
    assert lose_prize.file_id is None


@pytest.mark.asyncio
async def test_import_local_project_does_not_create_files_or_draw_history(
    client: AsyncClient,
    db_session: AsyncSession,
    test_user_token: str,
):
    response = await import_local_project(client, test_user_token)
    project_id = response.json()["project_id"]

    files = (await db_session.execute(
        select(File.id).where(File.project_id == project_id)
    )).scalars().all()
    rolls = (await db_session.execute(
        select(GachaRoll.id)
        .join(GachaSet, GachaRoll.gacha_set_id == GachaSet.id)
        .where(GachaSet.project_id == project_id)
    )).scalars().all()

    assert files == []
    assert rolls == []


@pytest.mark.asyncio
async def test_import_local_project_keeps_existing_project_data_unchanged(
    client: AsyncClient,
    db_session: AsyncSession,
    test_project: Project,
    test_file: File,
    test_target: Target,
    test_user_token: str,
):
    before = {
        "project": test_project.__dict__.copy(),
        "file": test_file.__dict__.copy(),
        "target": test_target.__dict__.copy(),
    }

    response = await import_local_project(client, test_user_token)

    assert response.status_code == 201
    await db_session.refresh(test_project)
    await db_session.refresh(test_file)
    await db_session.refresh(test_target)
    for name, record in (
        ("project", test_project),
        ("file", test_file),
        ("target", test_target),
    ):
        current = record.__dict__.copy()
        assert {
            key: value
            for key, value in current.items()
            if key != "_sa_instance_state"
        } == {
            key: value
            for key, value in before[name].items()
            if key != "_sa_instance_state"
        }


@pytest.mark.asyncio
async def test_import_local_project_with_unknown_tag_returns_422_and_creates_nothing(
    client: AsyncClient,
    db_session: AsyncSession,
    test_user_token: str,
):
    payload = local_project_payload()
    payload["gachas"][0]["prizes"][0]["tag_local_id"] = "missing-tag"

    response = await import_local_project(client, test_user_token, payload)
    project_count = len((await db_session.execute(
        select(Project.id).where(Project.name == "Imported Project")
    )).scalars().all())

    assert response.status_code == 422
    assert project_count == 0


@pytest.mark.asyncio
async def test_import_local_project_with_unsupported_format_returns_422_and_creates_nothing(
    client: AsyncClient,
    db_session: AsyncSession,
    test_user_token: str,
):
    payload = local_project_payload()
    payload["format"] = "unsupported-local"

    response = await import_local_project(client, test_user_token, payload)
    project_count = len((await db_session.execute(
        select(Project.id).where(Project.name == "Imported Project")
    )).scalars().all())

    assert response.status_code == 422
    assert project_count == 0


@pytest.mark.asyncio
async def test_import_local_project_with_duplicate_local_id_returns_422_and_creates_nothing(
    client: AsyncClient,
    db_session: AsyncSession,
    test_user_token: str,
):
    payload = local_project_payload()
    payload["tags"].append({**payload["tags"][0], "name": "Duplicate ID Tag"})

    response = await import_local_project(client, test_user_token, payload)
    project_count = len((await db_session.execute(
        select(Project.id).where(Project.name == "Imported Project")
    )).scalars().all())

    assert response.status_code == 422
    assert project_count == 0


@pytest.mark.asyncio
async def test_import_local_project_without_authentication_is_rejected(
    client: AsyncClient,
    db_session: AsyncSession,
):
    response = await client.post(
        "/api/projects/import/local",
        json=local_project_payload(),
    )
    project_count = len((await db_session.execute(
        select(Project.id).where(Project.name == "Imported Project")
    )).scalars().all())

    assert response.status_code in (401, 403)
    assert project_count == 0
