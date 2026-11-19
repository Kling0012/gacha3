import importlib.util
from pathlib import Path

import pytest
from alembic.config import Config
from alembic.script import ScriptDirectory
from httpx import AsyncClient
from pydantic import ValidationError
from sqlalchemy import JSON, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.gacha import GachaSet
from app.schemas.gacha import GachaSetCreate
from app.services.gacha_engine import (
    copy_gacha_set,
    create_gacha_set,
    update_gacha_set,
)


PITY_RULES_REVISION = "add_gacha_pity_rules_001"
VALID_PITY_RULES = [
    {
        "type": "total_count",
        "index": 1,
        "total_count": 10,
        "prize_ids": [1],
    }
]


def test_gacha_set_model_defines_nullable_json_pity_rules() -> None:
    column = GachaSet.__table__.columns["pity_rules"]

    assert isinstance(column.type, JSON)
    assert column.nullable is True


def test_gacha_set_create_accepts_valid_pity_rules() -> None:
    payload = GachaSetCreate(
        name="Rules Set",
        pity_enabled=True,
        pity_count=10,
        pity_rules=VALID_PITY_RULES,
    )

    assert payload.pity_rules == VALID_PITY_RULES


def test_gacha_set_create_rejects_unknown_pity_rule_type() -> None:
    invalid_rules = [{"type": "unknown", "index": 1}]

    with pytest.raises(ValidationError):
        GachaSetCreate(name="Invalid Rules Set", pity_rules=invalid_rules)


def test_pity_rules_migration_adds_and_removes_json_column(monkeypatch: pytest.MonkeyPatch) -> None:
    config = Config("backend/alembic.ini")
    config.set_main_option(
        "script_location",
        str(Path("backend/alembic").resolve()),
    )
    script = ScriptDirectory.from_config(config).get_revision(PITY_RULES_REVISION)
    spec = importlib.util.spec_from_file_location("pity_rules_migration", script.path)
    assert spec is not None and spec.loader is not None
    migration = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(migration)

    operations = []

    class FakeOperations:
        @staticmethod
        def add_column(table_name: str, column) -> None:
            operations.append(("add", table_name, column))

        @staticmethod
        def drop_column(table_name: str, column_name: str) -> None:
            operations.append(("drop", table_name, column_name))

    monkeypatch.setattr(migration, "op", FakeOperations)
    migration.upgrade()
    migration.downgrade()

    assert len(operations) == 2
    add_operation, drop_operation = operations
    assert add_operation[0] == "add"
    assert add_operation[1] == "gacha_sets"
    assert add_operation[2].name == "pity_rules"
    assert isinstance(add_operation[2].type, JSON)
    assert add_operation[2].nullable is True
    assert drop_operation == ("drop", "gacha_sets", "pity_rules")


@pytest.mark.asyncio
async def test_create_gacha_set_persists_pity_rules(db_session: AsyncSession, test_project) -> None:
    gacha_set = await create_gacha_set(
        db=db_session,
        project_id=test_project.id,
        name="Persisted Rules Set",
        pity_rules=VALID_PITY_RULES,
    )

    assert gacha_set.pity_rules == VALID_PITY_RULES


@pytest.mark.asyncio
async def test_update_gacha_set_replaces_pity_rules(db_session: AsyncSession, test_project) -> None:
    replacement_rules = [
        {
            "type": "every_n",
            "index": 1,
            "every_n": 5,
            "prize_ids": [2],
        }
    ]
    gacha_set = await create_gacha_set(
        db=db_session,
        project_id=test_project.id,
        name="Updated Rules Set",
        pity_rules=VALID_PITY_RULES,
    )

    updated_set = await update_gacha_set(
        db=db_session,
        gacha_set_id=gacha_set.id,
        pity_rules=replacement_rules,
    )

    assert updated_set.pity_rules == replacement_rules


@pytest.mark.asyncio
async def test_copy_gacha_set_preserves_pity_rules(db_session: AsyncSession, test_project) -> None:
    source_set = await create_gacha_set(
        db=db_session,
        project_id=test_project.id,
        name="Copy Rules Source",
        pity_rules=VALID_PITY_RULES,
    )

    copied_set = await copy_gacha_set(
        db=db_session,
        source_set_id=source_set.id,
        new_name="Copy Rules Destination",
    )

    assert copied_set.pity_rules == VALID_PITY_RULES


@pytest.mark.asyncio
async def test_create_gacha_set_api_returns_pity_rules(
    client: AsyncClient,
    test_project,
    test_user_token: str,
) -> None:
    response = await client.post(
        f"/api/projects/{test_project.id}/gacha-sets",
        headers={"Authorization": f"Bearer {test_user_token}"},
        json={
            "name": "API Rules Set",
            "pity_rules": VALID_PITY_RULES,
        },
    )

    assert response.status_code == 201
    assert response.json()["pity_rules"] == VALID_PITY_RULES


@pytest.mark.asyncio
async def test_create_gacha_set_api_rejects_invalid_pity_rules(
    client: AsyncClient,
    test_project,
    test_user_token: str,
) -> None:
    response = await client.post(
        f"/api/projects/{test_project.id}/gacha-sets",
        headers={"Authorization": f"Bearer {test_user_token}"},
        json={
            "name": "API Invalid Rules Set",
            "pity_rules": [{"type": "unknown", "index": 1}],
        },
    )

    assert response.status_code == 422


@pytest.mark.asyncio
async def test_update_gacha_set_rejects_cross_project_rules_change(
    client: AsyncClient,
    db_session: AsyncSession,
    test_project,
    test_other_project,
    test_other_user_token: str,
) -> None:
    source_set = await create_gacha_set(
        db=db_session,
        project_id=test_project.id,
        name="Protected Rules Source",
        pity_rules=VALID_PITY_RULES,
    )

    response = await client.patch(
        f"/api/projects/{test_other_project.id}/gacha-sets/{source_set.id}",
        headers={"Authorization": f"Bearer {test_other_user_token}"},
        json={"pity_rules": []},
    )

    assert response.status_code in {403, 404}
    await db_session.refresh(source_set)
    assert source_set.pity_rules == VALID_PITY_RULES


@pytest.mark.asyncio
async def test_copy_gacha_set_rejects_cross_project_source(
    client: AsyncClient,
    db_session: AsyncSession,
    test_project,
    test_other_project,
    test_other_user_token: str,
) -> None:
    source_set = await create_gacha_set(
        db=db_session,
        project_id=test_project.id,
        name="Protected Copy Source",
        pity_rules=VALID_PITY_RULES,
    )

    response = await client.post(
        f"/api/projects/{test_other_project.id}/gacha-sets/{source_set.id}/copy",
        headers={"Authorization": f"Bearer {test_other_user_token}"},
        json={"name": "Cross-project Copy"},
    )

    copy_count = await db_session.scalar(
        select(func.count()).select_from(GachaSet).where(GachaSet.source_set_id == source_set.id)
    )
    assert response.status_code in {403, 404}
    assert copy_count == 0


@pytest.mark.asyncio
async def test_create_gacha_set_without_pity_rules_preserves_existing_pity(
    db_session: AsyncSession,
    test_project,
) -> None:
    gacha_set = await create_gacha_set(
        db=db_session,
        project_id=test_project.id,
        name="Legacy Pity Set",
        pity_enabled=True,
        pity_count=90,
    )

    assert gacha_set.pity_enabled is True
    assert gacha_set.pity_count == 90
    assert gacha_set.pity_rules is None
