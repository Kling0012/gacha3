"""Behavior contract for associating a receive link with a logged-in account.

The implementation entry point is ``POST /api/my-links`` with Bearer auth.
The request body accepts either the public receive URL or its token as
``receive_link``. A link can be claimed by one account, and the public
receive page remains usable without authentication.
"""

from pathlib import Path

import pytest
from alembic import op
from alembic.config import Config
from alembic.script import ScriptDirectory
from alembic.script.revision import ResolutionError
from httpx import AsyncClient
from sqlalchemy import UniqueConstraint, text
from sqlalchemy.ext.asyncio import AsyncSession

from app.database import Base
from app.models.project import Project
from app.models.target import Target


LINKS_URL = "/api/my-links"
RECEIVE_INFO_URL_TEMPLATE = "/api/download/{}/info"
MIGRATION_REVISION_ID = "add_user_receive_links_001"
TABLE_NAME = "user_receive_links"
REPOSITORY_ROOT = Path(__file__).resolve().parents[3]


def _auth_headers(token: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {token}"}


async def _add_target(
    db_session: AsyncSession,
    project: Project,
    name: str,
    dl_token: str,
) -> Target:
    target = Target(
        project_id=project.id,
        name=name,
        dl_token=dl_token,
        is_archived=False,
    )
    db_session.add(target)
    await db_session.commit()
    await db_session.refresh(target)
    return target


async def _association_count(db_session: AsyncSession) -> int:
    result = await db_session.execute(
        text(f"SELECT COUNT(*) FROM {TABLE_NAME}")  # noqa: S608
    )
    return result.scalar_one()


def test_model_registers_user_receive_links_with_unique_target_claim():
    """A receive link can be persisted with its account and unique target claim."""
    table = Base.metadata.tables.get(TABLE_NAME)
    if table is None:
        pytest.fail(f"{TABLE_NAME} is not implemented")

    required_columns = {"id", "user_id", "target_id"}
    assert required_columns <= set(table.columns)
    assert table.columns["user_id"].nullable is False
    assert table.columns["target_id"].nullable is False
    assert {fk.target_fullname for fk in table.columns["user_id"].foreign_keys} == {
        "users.id"
    }
    assert {fk.target_fullname for fk in table.columns["target_id"].foreign_keys} == {
        "targets.id"
    }

    unique_target_claims = [
        constraint
        for constraint in table.constraints
        if isinstance(constraint, UniqueConstraint)
        and [column.name for column in constraint.columns] == ["target_id"]
    ]
    assert len(unique_target_claims) == 1


def test_migration_adds_user_receive_links_with_unique_target_claim(monkeypatch):
    """The named migration creates the association table and unique target claim."""
    alembic_config = Config(str(REPOSITORY_ROOT / "backend" / "alembic.ini"))
    alembic_config.set_main_option(
        "script_location",
        str(REPOSITORY_ROOT / "backend" / "alembic"),
    )
    script_directory = ScriptDirectory.from_config(alembic_config)
    try:
        revision = script_directory.revision_map.get_revision(MIGRATION_REVISION_ID)
    except ResolutionError:
        pytest.fail(f"revision {MIGRATION_REVISION_ID} is not implemented")

    created_tables = []
    created_unique_constraints = []

    def record_create_table(table_name, *columns_and_constraints, **kwargs):
        created_tables.append((table_name, columns_and_constraints, kwargs))

    def record_create_unique_constraint(table_name, *columns, **kwargs):
        created_unique_constraints.append((table_name, columns, kwargs))

    monkeypatch.setattr(op, "create_table", record_create_table)
    monkeypatch.setattr(
        op,
        "create_unique_constraint",
        record_create_unique_constraint,
    )

    revision.module.upgrade()

    matching_tables = [item for item in created_tables if item[0] == TABLE_NAME]
    assert len(matching_tables) == 1
    _, columns_and_constraints, _ = matching_tables[0]
    columns = {
        item.name: item
        for item in columns_and_constraints
        if item.__class__.__name__ == "Column"
    }
    assert {"user_id", "target_id"} <= set(columns)
    assert columns["user_id"].nullable is False
    assert columns["target_id"].nullable is False

    inline_unique_constraints = [
        item
        for item in columns_and_constraints
        if isinstance(item, UniqueConstraint)
        and [column.name for column in item.columns] == ["target_id"]
    ]
    separate_unique_constraints = [
        item
        for item in created_unique_constraints
        if item[0] == TABLE_NAME and list(item[1]) == ["target_id"]
    ]
    assert len(inline_unique_constraints + separate_unique_constraints) == 1


async def test_claim_with_token_returns_created_and_persists_account(
    client: AsyncClient,
    db_session: AsyncSession,
    test_user_token: str,
    test_project: Project,
    test_user,
):
    """A logged-in viewer can claim a receive link by submitting its token."""
    target = await _add_target(
        db_session,
        test_project,
        "TokenViewer",
        "example-token-receive-link",
    )

    response = await client.post(
        LINKS_URL,
        headers=_auth_headers(test_user_token),
        json={"receive_link": "example-token-receive-link"},
    )

    assert response.status_code == 201
    rows = (
        await db_session.execute(
            text(f"SELECT user_id, target_id FROM {TABLE_NAME}")  # noqa: S608
        )
    ).all()
    assert rows == [(test_user.id, target.id)]


async def test_claim_with_url_returns_created_and_persists_account(
    client: AsyncClient,
    db_session: AsyncSession,
    test_user_token: str,
    test_project: Project,
    test_user,
):
    """A logged-in viewer can claim a receive link by submitting its public URL."""
    target = await _add_target(
        db_session,
        test_project,
        "URLViewer",
        "example-url-receive-link",
    )

    response = await client.post(
        LINKS_URL,
        headers=_auth_headers(test_user_token),
        json={"receive_link": f"http://example.com/dl/{target.dl_token}"},
    )

    assert response.status_code == 201
    rows = (
        await db_session.execute(
            text(f"SELECT user_id, target_id FROM {TABLE_NAME}")  # noqa: S608
        )
    ).all()
    assert rows == [(test_user.id, target.id)]


async def test_duplicate_claim_by_same_account_returns_conflict(
    client: AsyncClient,
    db_session: AsyncSession,
    test_user_token: str,
    test_project: Project,
):
    """Submitting the same receive link again does not create a second row."""
    await _add_target(
        db_session,
        test_project,
        "DuplicateViewer",
        "example-duplicate-receive-link",
    )
    payload = {"receive_link": "example-duplicate-receive-link"}
    first_response = await client.post(
        LINKS_URL,
        headers=_auth_headers(test_user_token),
        json=payload,
    )
    assert first_response.status_code == 201

    second_response = await client.post(
        LINKS_URL,
        headers=_auth_headers(test_user_token),
        json=payload,
    )

    assert second_response.status_code == 409
    assert await _association_count(db_session) == 1


async def test_claim_of_already_claimed_link_by_other_account_returns_conflict(
    client: AsyncClient,
    db_session: AsyncSession,
    test_user_token: str,
    test_other_user_token: str,
    test_project: Project,
):
    """A second account cannot claim a receive link already owned by an account."""
    await _add_target(
        db_session,
        test_project,
        "ConflictedViewer",
        "example-conflicted-receive-link",
    )
    payload = {"receive_link": "example-conflicted-receive-link"}
    first_response = await client.post(
        LINKS_URL,
        headers=_auth_headers(test_user_token),
        json=payload,
    )
    assert first_response.status_code == 201

    second_response = await client.post(
        LINKS_URL,
        headers=_auth_headers(test_other_user_token),
        json=payload,
    )

    assert second_response.status_code == 409
    assert await _association_count(db_session) == 1


async def test_claim_without_authentication_returns_unauthorized(
    client: AsyncClient,
    db_session: AsyncSession,
    test_project: Project,
):
    """The claim endpoint is unavailable without a logged-in account."""
    await _add_target(
        db_session,
        test_project,
        "UnauthenticatedViewer",
        "example-unauthenticated-receive-link",
    )

    response = await client.post(
        LINKS_URL,
        json={"receive_link": "example-unauthenticated-receive-link"},
    )

    assert response.status_code == 401
    assert await _association_count(db_session) == 0


async def test_claim_with_unknown_token_returns_not_found(
    client: AsyncClient,
    db_session: AsyncSession,
    test_user_token: str,
):
    """An unknown receive token is not associated with the account."""
    response = await client.post(
        LINKS_URL,
        headers=_auth_headers(test_user_token),
        json={"receive_link": "example-unknown-receive-link"},
    )

    assert response.status_code == 404
    assert await _association_count(db_session) == 0


async def test_claim_with_missing_receive_link_returns_validation_error(
    client: AsyncClient,
    db_session: AsyncSession,
    test_user_token: str,
):
    """An empty claim request is rejected before creating an association."""
    response = await client.post(
        LINKS_URL,
        headers=_auth_headers(test_user_token),
        json={},
    )

    assert response.status_code == 422
    assert await _association_count(db_session) == 0


async def test_public_receive_info_remains_accessible_without_claim(
    client: AsyncClient,
    db_session: AsyncSession,
    test_project: Project,
    monkeypatch,
):
    """The existing public receive page stays usable and creates no association."""
    target = await _add_target(
        db_session,
        test_project,
        "PublicViewer",
        "example-public-receive-link",
    )

    from app.routers import download as download_router

    async def allow_request(*args, **kwargs):
        return None

    monkeypatch.setattr(download_router, "check_rate_limit", allow_request)
    response = await client.get(RECEIVE_INFO_URL_TEMPLATE.format(target.dl_token))

    assert response.status_code == 200
    assert await _association_count(db_session) == 0
