import asyncio
from datetime import datetime, timezone
from pathlib import Path

import pytest
from alembic import op
from alembic.config import Config
from alembic.script import ScriptDirectory
from sqlalchemy import DateTime

from app.models.target import Target
from app.routers import download as download_router
from app.routers.auth import get_current_user


REPOSITORY_ROOT = Path(__file__).resolve().parents[3]
FIELD_NAME = "receive_last_opened_at"


def receive_last_opened_at(target: Target) -> datetime | None:
    if not hasattr(target, FIELD_NAME):
        pytest.fail(f"Target.{FIELD_NAME} is not implemented")

    return getattr(target, FIELD_NAME)


def as_utc(value: datetime) -> datetime:
    if value.tzinfo is None:
        return value.replace(tzinfo=timezone.utc)
    return value.astimezone(timezone.utc)


@pytest.fixture
def no_download_rate_limit(monkeypatch: pytest.MonkeyPatch):
    async def allow_request(*args, **kwargs):
        return None

    monkeypatch.setattr(download_router, "check_rate_limit", allow_request)


def test_target_model_receive_last_opened_at_is_nullable_timestamp():
    assert FIELD_NAME in Target.__table__.columns

    column = Target.__table__.columns[FIELD_NAME]
    assert isinstance(column.type, DateTime)
    assert column.nullable is True


def test_migration_adds_nullable_receive_last_opened_at(monkeypatch: pytest.MonkeyPatch):
    alembic_config = Config(str(REPOSITORY_ROOT / "backend" / "alembic.ini"))
    alembic_config.set_main_option(
        "script_location",
        str(REPOSITORY_ROOT / "backend" / "alembic"),
    )
    script_directory = ScriptDirectory.from_config(alembic_config)
    # head ではなくリビジョン ID で引く（後ろに migration が足されても、この migration の中身だけを見る）
    revision = script_directory.revision_map.get_revision("add_receive_last_opened_at_001")
    added_columns = []

    def record_add_column(table_name, column, **kwargs):
        added_columns.append((table_name, column))

    monkeypatch.setattr(op, "add_column", record_add_column)
    revision.module.upgrade()

    matching = [
        column
        for table_name, column in added_columns
        if table_name == "targets" and column.name == FIELD_NAME
    ]
    assert len(matching) == 1
    assert matching[0].nullable is True


async def test_download_info_valid_link_records_first_open(
    client,
    db_session,
    test_target: Target,
    no_download_rate_limit,
):
    opened_at = datetime.now(timezone.utc)

    response = await client.get(f"/api/download/{test_target.dl_token}/info")
    checked_at = datetime.now(timezone.utc)

    assert response.status_code == 200
    await db_session.refresh(test_target)
    stored_at = receive_last_opened_at(test_target)
    assert stored_at is not None
    assert opened_at <= as_utc(stored_at) <= checked_at


async def test_download_info_second_open_keeps_first_open_time(
    client,
    db_session,
    test_target: Target,
    no_download_rate_limit,
):
    first_response = await client.get(f"/api/download/{test_target.dl_token}/info")
    assert first_response.status_code == 200
    await db_session.refresh(test_target)
    first_opened_at = receive_last_opened_at(test_target)

    await asyncio.sleep(0.002)
    second_response = await client.get(f"/api/download/{test_target.dl_token}/info")
    assert second_response.status_code == 200
    await db_session.refresh(test_target)

    assert receive_last_opened_at(test_target) == first_opened_at


async def test_download_info_invalid_link_does_not_record_open(
    client,
    db_session,
    test_target: Target,
    no_download_rate_limit,
):
    response = await client.get("/api/download/example-invalid-dl-token/info")

    assert response.status_code == 404
    await db_session.refresh(test_target)
    assert receive_last_opened_at(test_target) is None


async def test_download_info_disabled_link_does_not_record_open(
    client,
    db_session,
    test_archived_target: Target,
    no_download_rate_limit,
):
    response = await client.get(f"/api/download/{test_archived_target.dl_token}/info")

    assert response.status_code == 200
    await db_session.refresh(test_archived_target)
    assert receive_last_opened_at(test_archived_target) is None


async def test_targets_list_distributor_view_does_not_record_open(
    client,
    db_session,
    test_user,
    test_project,
    test_target: Target,
):
    async def current_distributor():
        return test_user

    client._transport.app.dependency_overrides[get_current_user] = current_distributor

    response = await client.get(f"/api/projects/{test_project.id}/targets")

    assert response.status_code == 200
    await db_session.refresh(test_target)
    assert receive_last_opened_at(test_target) is None


async def test_targets_list_exposes_null_receive_last_opened_at(
    client,
    test_user,
    test_project,
    test_target: Target,
):
    async def current_distributor():
        return test_user

    client._transport.app.dependency_overrides[get_current_user] = current_distributor
    assert receive_last_opened_at(test_target) is None

    response = await client.get(f"/api/projects/{test_project.id}/targets")

    assert response.status_code == 200
    items = response.json()["items"]
    target_item = next(item for item in items if item["id"] == test_target.id)
    assert FIELD_NAME in target_item
    assert target_item[FIELD_NAME] is None


async def test_targets_list_exposes_recorded_receive_last_opened_at(
    client,
    db_session,
    test_user,
    test_project,
    test_target: Target,
    no_download_rate_limit,
):
    async def current_distributor():
        return test_user

    response = await client.get(f"/api/download/{test_target.dl_token}/info")
    assert response.status_code == 200
    await db_session.refresh(test_target)
    recorded_at = receive_last_opened_at(test_target)
    assert recorded_at is not None

    client._transport.app.dependency_overrides[get_current_user] = current_distributor
    list_response = await client.get(f"/api/projects/{test_project.id}/targets")

    assert list_response.status_code == 200
    items = list_response.json()["items"]
    target_item = next(item for item in items if item["id"] == test_target.id)
    assert FIELD_NAME in target_item
    assert datetime.fromisoformat(target_item[FIELD_NAME]) == recorded_at
