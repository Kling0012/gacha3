"""Storage and API validation contracts for GachaSet.pity_rules."""

from pathlib import Path

from alembic import op
from alembic.config import Config
from alembic.script import ScriptDirectory
from sqlalchemy import JSON

from app.models.gacha import GachaSet


FIELD_NAME = "pity_rules"
REPOSITORY_ROOT = Path(__file__).resolve().parents[3]
SETS_PATH = "/api/projects/{project_id}/gacha-sets"


def _headers(token: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {token}"}


def _payload(**kwargs) -> dict:
    payload = {
        "name": "Pity Rules Gacha",
        "draw_mode": "repeatable",
        "probability_mode": "weight",
    }
    payload.update(kwargs)
    return payload


def _rule(rule_type: str) -> dict:
    rules = {
        "count": {"type": "count", "index": 0, "count": 10},
        "point": {"type": "point", "index": 1, "point_threshold": 100},
        "per_draw": {
            "type": "per_draw",
            "index": 2,
            "draw_count": 30,
            "minimum_count": 2,
            "tag_ids": [101, 102],
        },
        "every_n": {"type": "every_n", "index": 3, "every_n": 20},
    }
    return rules[rule_type]


def test_gacha_set_model_defines_nullable_pity_rules_json_column():
    assert FIELD_NAME in GachaSet.__table__.columns

    column = GachaSet.__table__.columns[FIELD_NAME]
    assert isinstance(column.type, JSON)
    assert column.nullable is True


def test_migration_head_adds_nullable_pity_rules_json_column(monkeypatch):
    alembic_config = Config(str(REPOSITORY_ROOT / "backend" / "alembic.ini"))
    alembic_config.set_main_option(
        "script_location",
        str(REPOSITORY_ROOT / "backend" / "alembic"),
    )
    script_directory = ScriptDirectory.from_config(alembic_config)
    head_revision = script_directory.revision_map.get_revision(
        script_directory.get_current_head()
    )
    added_columns = []

    def record_add_column(table_name, column, **kwargs):
        added_columns.append((table_name, column))

    monkeypatch.setattr(op, "add_column", record_add_column)
    head_revision.module.upgrade()

    matching = [
        column
        for table_name, column in added_columns
        if table_name == GachaSet.__tablename__ and column.name == FIELD_NAME
    ]
    assert len(matching) == 1
    assert isinstance(matching[0].type, JSON)
    assert matching[0].nullable is True


async def test_create_gacha_set_accepts_count_pity_rule(
    client,
    db_session,
    test_user_token: str,
    test_project,
):
    rules = [_rule("count")]

    response = await client.post(
        SETS_PATH.format(project_id=test_project.id),
        json=_payload(pity_rules=rules),
        headers=_headers(test_user_token),
    )

    assert response.status_code == 201
    assert response.json()[FIELD_NAME] == rules
    stored = await db_session.get(GachaSet, response.json()["id"])
    assert stored.pity_rules == rules


async def test_create_gacha_set_accepts_point_pity_rule(
    client,
    db_session,
    test_user_token: str,
    test_project,
):
    rules = [_rule("point")]

    response = await client.post(
        SETS_PATH.format(project_id=test_project.id),
        json=_payload(pity_rules=rules),
        headers=_headers(test_user_token),
    )

    assert response.status_code == 201
    assert response.json()[FIELD_NAME] == rules
    stored = await db_session.get(GachaSet, response.json()["id"])
    assert stored.pity_rules == rules


async def test_create_gacha_set_accepts_per_draw_pity_rule(
    client,
    db_session,
    test_user_token: str,
    test_project,
):
    rules = [_rule("per_draw")]

    response = await client.post(
        SETS_PATH.format(project_id=test_project.id),
        json=_payload(pity_rules=rules),
        headers=_headers(test_user_token),
    )

    assert response.status_code == 201
    assert response.json()[FIELD_NAME] == rules
    stored = await db_session.get(GachaSet, response.json()["id"])
    assert stored.pity_rules == rules


async def test_create_gacha_set_accepts_every_n_pity_rule(
    client,
    db_session,
    test_user_token: str,
    test_project,
):
    rules = [_rule("every_n")]

    response = await client.post(
        SETS_PATH.format(project_id=test_project.id),
        json=_payload(pity_rules=rules),
        headers=_headers(test_user_token),
    )

    assert response.status_code == 201
    assert response.json()[FIELD_NAME] == rules
    stored = await db_session.get(GachaSet, response.json()["id"])
    assert stored.pity_rules == rules


async def test_create_gacha_set_without_pity_rules_defaults_to_none(
    client,
    test_user_token: str,
    test_project,
):
    response = await client.post(
        SETS_PATH.format(project_id=test_project.id),
        json=_payload(),
        headers=_headers(test_user_token),
    )

    assert response.status_code == 201
    assert response.json()[FIELD_NAME] is None
    assert response.json()["pity_enabled"] is False
    assert response.json()["pity_count"] is None


async def test_update_gacha_set_persists_pity_rules(
    client,
    db_session,
    test_user_token: str,
    test_project,
    test_gacha_set: GachaSet,
):
    rules = [_rule("per_draw"), _rule("every_n")]

    response = await client.patch(
        f"{SETS_PATH.format(project_id=test_project.id)}/{test_gacha_set.id}",
        json={FIELD_NAME: rules},
        headers=_headers(test_user_token),
    )

    assert response.status_code == 200
    assert response.json()[FIELD_NAME] == rules
    await db_session.refresh(test_gacha_set)
    assert test_gacha_set.pity_rules == rules


async def test_create_gacha_set_with_missing_pity_rule_type_returns_422(
    client,
    test_user_token: str,
    test_project,
):
    rule = _rule("every_n")
    rule.pop("type")

    response = await client.post(
        SETS_PATH.format(project_id=test_project.id),
        json=_payload(pity_rules=[rule]),
        headers=_headers(test_user_token),
    )

    assert response.status_code == 422


async def test_create_gacha_set_with_unknown_pity_rule_type_returns_422(
    client,
    test_user_token: str,
    test_project,
):
    response = await client.post(
        SETS_PATH.format(project_id=test_project.id),
        json=_payload(pity_rules=[{"type": "unknown", "index": 0}]),
        headers=_headers(test_user_token),
    )

    assert response.status_code == 422


async def test_create_gacha_set_with_zero_pity_threshold_returns_422(
    client,
    test_user_token: str,
    test_project,
):
    rule = _rule("every_n")
    rule["every_n"] = 0

    response = await client.post(
        SETS_PATH.format(project_id=test_project.id),
        json=_payload(pity_rules=[rule]),
        headers=_headers(test_user_token),
    )

    assert response.status_code == 422


async def test_create_gacha_set_with_minimum_count_above_draw_count_returns_422(
    client,
    test_user_token: str,
    test_project,
):
    rule = _rule("per_draw")
    rule["minimum_count"] = rule["draw_count"] + 1

    response = await client.post(
        SETS_PATH.format(project_id=test_project.id),
        json=_payload(pity_rules=[rule]),
        headers=_headers(test_user_token),
    )

    assert response.status_code == 422
