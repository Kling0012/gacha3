"""Tests for importing a local gacha configuration into a new project."""

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.gacha import GachaPrize, GachaRoll, GachaSet
from app.models.prize_tag import PrizeTag
from app.models.project import Project


IMPORT_URL = "/api/projects/import-local"


def local_configuration():
    return {
        "project": {
            "name": "Imported Project",
            "description": "Created from a local configuration",
            "is_public": False,
            "allow_search": False,
        },
        "tags": [
            {
                "local_id": "tag-1",
                "name": "SSR",
                "color": "#FFC857",
                "probability": 1.5,
                "sort_order": 2,
            }
        ],
        "gacha_sets": [
            {
                "local_id": "set-1",
                "name": "Local Gacha",
                "description": "Configured locally",
                "draw_mode": "repeatable",
                "probability_mode": "fixed",
                "pity": {"enabled": True, "count": 90},
                "point_settings": {"cost": 5, "max": 100},
                "prizes": [
                    {
                        "local_id": "prize-1",
                        "tag_local_id": "tag-1",
                        "name": "SSR Prize",
                        "description": "Example prize",
                        "weight": 1,
                        "is_lose": False,
                    },
                    {
                        "local_id": "prize-2",
                        "name": "Miss",
                        "weight": 9,
                        "is_lose": True,
                        "lose_message": "はずれ",
                    },
                ],
                "listeners": [
                    {
                        "local_id": "listener-1",
                        "event": "prize_acquired",
                        "prize_local_id": "prize-1",
                        "action": {"type": "notify"},
                    }
                ],
            }
        ],
        "draw_history": [
            {"local_id": "roll-1", "set_local_id": "set-1", "prize_local_id": "prize-1"}
        ],
    }


async def post_configuration(client, token, configuration=None):
    return await client.post(
        IMPORT_URL,
        json=local_configuration() if configuration is None else configuration,
        headers={"Authorization": f"Bearer {token}"},
    )


async def import_and_read_sets(client, token, db_session: AsyncSession):
    response = await post_configuration(client, token)
    assert response.status_code == 201, response.text
    body = response.json()
    project = await db_session.get(Project, body["project_id"])
    result = await db_session.execute(
        select(GachaSet).where(GachaSet.project_id == project.id)
    )
    sets = sorted(result.scalars().all(), key=lambda gacha_set: gacha_set.name)
    return body, project, sets


async def test_import_local_gacha_requires_authentication(client):
    response = await client.post(IMPORT_URL, json=local_configuration())

    assert response.status_code == 401


async def test_import_local_gacha_creates_owned_project_with_draft_set(
    client, test_user, test_user_token, db_session
):
    response = await post_configuration(client, test_user_token)

    assert response.status_code == 201, response.text
    project = await db_session.get(Project, response.json()["project_id"])
    assert project.created_by == test_user.id
    result = await db_session.execute(
        select(GachaSet).where(GachaSet.project_id == project.id)
    )
    sets = result.scalars().all()
    assert len(sets) == 1
    assert sets[0].status == "draft"


async def test_import_local_gacha_preserves_set_rules_and_points(
    client, test_user_token
):
    response = await post_configuration(client, test_user_token)

    assert response.status_code == 201, response.text
    imported_set = response.json()["gacha_sets"][0]
    assert imported_set["draw_mode"] == "repeatable"
    assert imported_set["probability_mode"] == "fixed"
    assert imported_set["pity_enabled"] is True
    assert imported_set["pity_count"] == 90
    assert imported_set["point_settings"] == {"cost": 5, "max": 100}


async def test_import_local_gacha_creates_project_scoped_mapped_tags(
    client, test_user_token, db_session
):
    response = await post_configuration(client, test_user_token)

    assert response.status_code == 201, response.text
    body = response.json()
    project = await db_session.get(Project, body["project_id"])
    tag = await db_session.get(PrizeTag, body["tag_id_map"]["tag-1"])
    assert tag.project_id == project.id
    assert tag.name == "SSR"
    assert tag.color == "#FFC857"
    assert float(tag.probability) == 1.5
    assert tag.sort_order == 2


async def test_import_local_gacha_replaces_local_identifiers_with_database_ids(
    client, test_user_token, db_session
):
    body, project, sets = await import_and_read_sets(client, test_user_token, db_session)

    assert sets[0].id == body["gacha_set_id_map"]["set-1"]
    tag = await db_session.get(PrizeTag, body["tag_id_map"]["tag-1"])
    assert tag.project_id == project.id
    assert project.id == body["project_id"]


async def test_import_local_gacha_creates_prizes_with_mapped_references(
    client, test_user_token, db_session
):
    body, project, sets = await import_and_read_sets(client, test_user_token, db_session)

    result = await db_session.execute(
        select(GachaPrize).where(GachaPrize.gacha_set_id == sets[0].id)
    )
    prizes = sorted(result.scalars().all(), key=lambda prize: prize.name)
    assert len(prizes) == 2
    assert body["prize_id_map"] == {
        "prize-1": prizes[1].id,
        "prize-2": prizes[0].id,
    }
    assert prizes[1].tag_id == body["tag_id_map"]["tag-1"]
    assert prizes[0].is_lose is True
    assert prizes[0].lose_message == "はずれ"


async def test_import_local_gacha_creates_listeners_with_mapped_prizes(
    client, test_user_token, db_session
):
    body, project, sets = await import_and_read_sets(client, test_user_token, db_session)

    listener = body["listeners"][0]
    assert listener["id"] == body["listener_id_map"]["listener-1"]
    assert listener["event"] == "prize_acquired"
    assert listener["prize_id"] == body["prize_id_map"]["prize-1"]
    assert listener["action"] == {"type": "notify"}


async def test_import_local_gacha_excludes_draw_history(
    client, test_user_token, db_session
):
    body, project, sets = await import_and_read_sets(client, test_user_token, db_session)

    roll_count = (await db_session.execute(select(func.count()).select_from(GachaRoll))).scalar_one()
    assert roll_count == 0
    assert "draw_history" not in body


async def test_import_local_gacha_does_not_mix_with_existing_project(
    client, test_user_token, test_user, db_session
):
    existing = Project(
        name="Existing Project",
        created_by=test_user.id,
        is_public=True,
        allow_search=True,
    )
    db_session.add(existing)
    await db_session.commit()

    body, project, sets = await import_and_read_sets(client, test_user_token, db_session)

    assert project.id != existing.id
    assert all(gacha_set.project_id == project.id for gacha_set in sets)
    result = await db_session.execute(
        select(PrizeTag).where(PrizeTag.project_id == existing.id)
    )
    assert result.scalars().all() == []


async def test_import_local_gacha_rejects_unknown_tag_reference(
    client, test_user_token, db_session
):
    configuration = local_configuration()
    configuration["gacha_sets"][0]["prizes"][0]["tag_local_id"] = "missing-tag"

    response = await post_configuration(client, test_user_token, configuration)

    assert response.status_code == 422
    project_count = (
        await db_session.execute(select(func.count()).select_from(Project))
    ).scalar_one()
    assert project_count == 0


async def test_import_local_gacha_rejects_unknown_listener_prize_reference(
    client, test_user_token, db_session
):
    configuration = local_configuration()
    configuration["gacha_sets"][0]["listeners"][0]["prize_local_id"] = "missing-prize"

    response = await post_configuration(client, test_user_token, configuration)

    assert response.status_code == 422
    project_count = (
        await db_session.execute(select(func.count()).select_from(Project))
    ).scalar_one()
    assert project_count == 0


async def test_import_local_gacha_creates_independent_projects_for_repeated_payload(
    client, test_user_token, db_session
):
    first_body, first_project, first_sets = await import_and_read_sets(
        client, test_user_token, db_session
    )
    second_body, second_project, second_sets = await import_and_read_sets(
        client, test_user_token, db_session
    )

    assert first_project.id != second_project.id
    assert first_sets[0].id != second_sets[0].id
    assert set(first_body["tag_id_map"].values()).isdisjoint(second_body["tag_id_map"].values())
    assert set(first_body["prize_id_map"].values()).isdisjoint(second_body["prize_id_map"].values())
    assert set(first_body["listener_id_map"].values()).isdisjoint(
        second_body["listener_id_map"].values()
    )
