"""Tests for Target receive_last_opened_at tracking."""
from contextlib import redirect_stdout
from datetime import datetime, timezone
from io import StringIO
from pathlib import Path
import asyncio
import re

import pytest
from alembic import command
from alembic.config import Config
from httpx import AsyncClient
from sqlalchemy import DateTime
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.project import Project
from app.models.target import Target


RECEIVE_COLUMN = "receive_last_opened_at"


def test_target_model_receive_last_opened_at_is_nullable():
    """Target metadata defines the tracking timestamp as nullable."""
    column = Target.__table__.columns[RECEIVE_COLUMN]

    assert isinstance(column.type, DateTime)
    assert column.nullable is True


def test_targets_migration_adds_nullable_receive_last_opened_at_column():
    """The Alembic head adds the nullable timestamp to targets."""
    repository_root = Path(__file__).resolve().parents[3]
    alembic_config = Config(str(repository_root / "backend" / "alembic.ini"))
    alembic_config.set_main_option(
        "script_location", str(repository_root / "backend" / "alembic")
    )
    alembic_config.set_main_option("sqlalchemy.url", "sqlite+aiosqlite://")

    migration_output = StringIO()
    with redirect_stdout(migration_output):
        command.upgrade(alembic_config, "head", sql=True)

    migration_sql = migration_output.getvalue()
    assert RECEIVE_COLUMN in migration_sql
    assert re.search(
        rf"ADD COLUMN {RECEIVE_COLUMN} .*\bNULL\b",
        migration_sql,
        re.IGNORECASE,
    )


@pytest.mark.asyncio
async def test_download_info_valid_token_records_current_timestamp(
    client: AsyncClient,
    db_session: AsyncSession,
    test_project: Project,
):
    """A successful download-info access stores the current UTC timestamp."""
    target = Target(
        project_id=test_project.id,
        name="Viewer",
        dl_token="example-token-valid",
        is_archived=False,
    )
    db_session.add(target)
    await db_session.commit()

    before = datetime.now(timezone.utc)
    response = await client.get(f"/api/download/{target.dl_token}/info")
    after = datetime.now(timezone.utc)

    assert response.status_code == 200
    await db_session.refresh(target)
    recorded_at = target.receive_last_opened_at
    assert recorded_at is not None
    if recorded_at.tzinfo is None:
        recorded_at = recorded_at.replace(tzinfo=timezone.utc)
    assert before <= recorded_at <= after


@pytest.mark.asyncio
async def test_download_info_second_access_updates_receive_timestamp(
    client: AsyncClient,
    db_session: AsyncSession,
    test_project: Project,
):
    """Each successful download-info access refreshes the last-opened timestamp."""
    target = Target(
        project_id=test_project.id,
        name="Viewer",
        dl_token="example-token-repeat",
        is_archived=False,
    )
    db_session.add(target)
    await db_session.commit()

    first_response = await client.get(f"/api/download/{target.dl_token}/info")
    await db_session.refresh(target)
    first_recorded_at = target.receive_last_opened_at
    assert first_response.status_code == 200
    assert first_recorded_at is not None

    await asyncio.sleep(0.01)
    second_response = await client.get(f"/api/download/{target.dl_token}/info")
    await db_session.refresh(target)
    second_recorded_at = target.receive_last_opened_at

    assert second_response.status_code == 200
    assert second_recorded_at is not None
    assert second_recorded_at > first_recorded_at


@pytest.mark.asyncio
async def test_download_info_invalid_token_does_not_record_timestamp(
    client: AsyncClient,
    db_session: AsyncSession,
    test_project: Project,
):
    """An invalid download token leaves every target unopened."""
    target = Target(
        project_id=test_project.id,
        name="Viewer",
        dl_token="example-token-active",
        is_archived=False,
    )
    db_session.add(target)
    await db_session.commit()

    response = await client.get("/api/download/example-token-invalid/info")

    assert response.status_code == 404
    await db_session.refresh(target)
    assert target.receive_last_opened_at is None


@pytest.mark.asyncio
async def test_download_info_archived_target_does_not_record_timestamp(
    client: AsyncClient,
    db_session: AsyncSession,
    test_project: Project,
):
    """A deactivated download link reports archived status without recording access."""
    target = Target(
        project_id=test_project.id,
        name="Viewer_archived",
        archived_name="Viewer",
        dl_token="example-token-archived",
        is_archived=True,
    )
    db_session.add(target)
    await db_session.commit()

    response = await client.get(f"/api/download/{target.dl_token}/info")

    assert response.status_code == 200
    assert response.json()["is_archived"] is True
    await db_session.refresh(target)
    assert target.receive_last_opened_at is None


@pytest.mark.asyncio
async def test_project_targets_list_exposes_receive_last_opened_at(
    client: AsyncClient,
    db_session: AsyncSession,
    test_project: Project,
    test_user_token: str,
):
    """The project targets list returns the persisted last-opened timestamp."""
    recorded_at = datetime(2026, 11, 18, 1, 2, 3, tzinfo=timezone.utc)
    target = Target(
        project_id=test_project.id,
        name="Viewer",
        dl_token="example-token-listed",
        is_archived=False,
        receive_last_opened_at=recorded_at,
    )
    db_session.add(target)
    await db_session.commit()

    response = await client.get(
        f"/api/projects/{test_project.id}/targets",
        headers={"Authorization": f"Bearer {test_user_token}"},
    )

    assert response.status_code == 200
    target_data = next(
        item for item in response.json()["items"] if item["id"] == target.id
    )
    assert datetime.fromisoformat(target_data[RECEIVE_COLUMN]) == recorded_at


@pytest.mark.asyncio
async def test_project_targets_list_does_not_record_receive_timestamp(
    client: AsyncClient,
    db_session: AsyncSession,
    test_project: Project,
    test_user_token: str,
):
    """Opening the distributor target list itself does not mark download links opened."""
    target = Target(
        project_id=test_project.id,
        name="Viewer",
        dl_token="example-token-list-view",
        is_archived=False,
    )
    db_session.add(target)
    await db_session.commit()

    response = await client.get(
        f"/api/projects/{test_project.id}/targets",
        headers={"Authorization": f"Bearer {test_user_token}"},
    )

    assert response.status_code == 200
    await db_session.refresh(target)
    assert target.receive_last_opened_at is None
