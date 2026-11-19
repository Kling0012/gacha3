import json
import pathlib
import pytest
import sqlalchemy as sa
from sqlalchemy import select

from app.database import Base
from app.main import app
from app.models.gacha import GachaSet, GachaSetStatus, DrawMode
from app.models.project import Project
from app.schemas.gacha import GachaSetCreate, GachaSetResponse, GachaSetUpdate


MIGRATIONS = pathlib.Path(__file__).parents[3] / "backend" / "alembic" / "versions"


def _owner(client, token):
    client.headers["Authorization"] = f"Bearer {token}"


def _gacha_payload(**overrides):
    payload = {
        "name": "Pity Rules Gacha",
        "draw_mode": "repeatable",
        "probability_mode": "weight",
        "pity_enabled": False,
        "pity_rules": [
            {"index": 0, "type": "per_draw", "draw_count": 10, "minimum_count": 1, "tag_ids": [3]}
        ],
    }
    payload.update(overrides)
    return payload


async def _create_project(db_session, test_user):
    project = Project(
        name="Pity Rules Project",
        created_by=test_user.id,
        status="active",
    )
    db_session.add(project)
    await db_session.commit()
    await db_session.refresh(project)
    return project


async def _create_gacha_set(db_session, project, **overrides):
    values = {
        "project_id": project.id,
        "name": "Stored Pity Rules Gacha",
        "draw_mode": DrawMode.REPEATABLE.value,
        "status": GachaSetStatus.DRAFT.value,
    }
    values.update(overrides)
    gacha_set = GachaSet(**values)
    db_session.add(gacha_set)
    await db_session.commit()
    await db_session.refresh(gacha_set)
    return gacha_set


async def test_gacha_set_persists_pity_rules_as_json(db_session, test_project):
    rules = [
        {"index": 1, "type": "per_draw", "draw_count": 10, "minimum_count": 2, "tag_ids": [3]},
    ]
    gacha_set = await _create_gacha_set(db_session, project=test_project)

    gacha_set.pity_rules = rules
    db_session.add(gacha_set)
    await db_session.commit()

    result = await db_session.execute(
        select(GachaSet.pity_rules).where(GachaSet.id == gacha_set.id)
    )
    assert result.scalar_one() == rules


async def test_gacha_set_loads_null_pity_rules_for_existing_row(db_session, test_project):
    gacha_set = await _create_gacha_set(db_session, project=test_project)
    assert gacha_set.pity_rules is None


async def test_create_gacha_set_accepts_and_returns_pity_rules(client, db_session, test_user, test_user_token):
    _owner(client, test_user_token)
    project = await _create_project(db_session, test_user)

    response = await client.post(
        f"/api/projects/{project.id}/gacha-sets",
        json=_gacha_payload(),
    )

    assert response.status_code == 201, response.text
    assert response.json()["pity_rules"] == _gacha_payload()["pity_rules"]


async def test_create_gacha_set_returns_422_for_invalid_pity_rules(client, db_session, test_user, test_user_token):
    _owner(client, test_user_token)
    project = await _create_project(db_session, test_user)

    response = await client.post(
        f"/api/projects/{project.id}/gacha-sets",
        json=_gacha_payload(pity_rules=[{"index": 0, "type": "unknown"}]),
    )

    assert response.status_code == 422, response.text


async def test_update_gacha_set_replaces_pity_rules(client, db_session, test_user, test_user_token):
    _owner(client, test_user_token)
    project = await _create_project(db_session, test_user)
    gacha_set = await _create_gacha_set(db_session, project=project)
    rules = [{"index": 0, "type": "every_n", "every_n": 5}]

    response = await client.patch(
        f"/api/projects/{project.id}/gacha-sets/{gacha_set.id}",
        json={"pity_rules": rules},
    )

    assert response.status_code == 200, response.text
    assert response.json()["pity_rules"] == rules
    await db_session.refresh(gacha_set)
    assert gacha_set.pity_rules == rules


def test_gacha_set_schema_serializes_json_pity_rules():
    rules = [
        {"index": 0, "type": "per_draw", "draw_count": 10, "minimum_count": 1, "tag_ids": [3]},
    ]
    response = GachaSetResponse(
        id=1,
        project_id=1,
        name="Schema Gacha",
        status="draft",
        draw_mode="repeatable",
        probability_mode="weight",
        pity_rules=rules,
        created_at="2026-01-01T00:00:00",
    )

    assert json.loads(response.model_dump_json())["pity_rules"] == rules


def test_create_gacha_set_schema_rejects_invalid_pity_rules():
    invalid_values = [
        "ten",
        {"index": 0},
        [{"index": 0, "type": "unknown"}],
        [{"index": 0, "type": "per_draw", "draw_count": 0, "minimum_count": 1, "tag_ids": [3]}],
        [{"index": 0, "type": "every_n", "every_n": 0}],
        [{"index": 0, "type": "total_count", "total_count": 0}],
        [{"index": -1, "type": "every_n", "every_n": 5}],
    ]

    for invalid_value in invalid_values:
        with pytest.raises(ValueError):
            GachaSetCreate(**_gacha_payload(pity_rules=invalid_value))


def test_update_gacha_set_schema_rejects_invalid_pity_rules():
    with pytest.raises(ValueError):
        GachaSetUpdate(pity_rules=["ten"])


def test_database_migration_adds_nullable_pity_rules_json():
    migration_paths = [
        path
        for path in MIGRATIONS.glob("*.py")
        if "pity_rules" in path.read_text(encoding="utf-8")
    ]
    assert migration_paths, "migration adding pity_rules is not implemented"

    valid_additions = []
    for path in migration_paths:
        source = path.read_text(encoding="utf-8")
        valid_additions.append(
            "op.add_column(" in source
            and "sa.JSON" in source
            and "nullable=True" in source
            and "op.drop_column(" in source
            and '"pity_rules"' in source
        )

    assert any(valid_additions)


def test_pity_rules_migration_is_connected_to_revision_chain():
    migration_paths = [
        path for path in MIGRATIONS.glob("*.py") if "pity_rules" in path.read_text(encoding="utf-8")
    ]
    assert migration_paths, "migration adding pity_rules is not implemented"

    source = "\n".join(path.read_text(encoding="utf-8") for path in migration_paths)
    assert 'revision: str = "' in source
    assert 'down_revision: Union[str, Sequence[str], None] = "' in source


async def test_base_metadata_contains_nullable_pity_rules_column():
    table = Base.metadata.tables["gacha_sets"]
    assert "pity_rules" in table.columns
    assert isinstance(table.columns["pity_rules"].type, sa.JSON)
    assert table.columns["pity_rules"].nullable is True


def test_gacha_roll_route_is_unchanged_when_pity_rules_present():
    openapi_paths = app.openapi()["paths"]
    roll_path = "/api/projects/{project_id}/gacha-sets/{gacha_set_id}/roll"
    assert "post" in openapi_paths[roll_path]
