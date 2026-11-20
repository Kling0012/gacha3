"""Behavior contract for viewer receive links (issue #28).

Implementation entry points exercised here:

- the ``viewer_receive_links`` table registered on ``Base.metadata``
- the Alembic revision that creates that table
- ``POST /api/me/receive-links`` with a bearer-authenticated user

The public receive page (``GET /api/download/{dl_token}/info``) must stay
usable without a login.
"""

from pathlib import Path

import pytest
import sqlalchemy as sa
from alembic import op
from alembic.config import Config
from alembic.script import ScriptDirectory
from httpx import AsyncClient
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from app.database import Base
from app.models.target import Target
from app.models.user import User
from app.routers import download as download_router


RECEIVE_LINKS_URL = "/api/me/receive-links"
TABLE_NAME = "viewer_receive_links"
REPOSITORY_ROOT = Path(__file__).resolve().parents[3]


def _auth_headers(token: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {token}"}


async def _post_link(client: AsyncClient, token: str, link: str):
    return await client.post(
        RECEIVE_LINKS_URL,
        json={"link": link},
        headers=_auth_headers(token),
    )


async def _count_rows(db_session: AsyncSession, user_id: int) -> int:
    result = await db_session.execute(
        text("SELECT COUNT(*) FROM viewer_receive_links WHERE user_id = :user_id"),
        {"user_id": user_id},
    )
    return result.scalar_one()


def _receive_links_table():
    table = Base.metadata.tables.get(TABLE_NAME)
    if table is None:
        pytest.fail(f"{TABLE_NAME} table is not implemented")
    return table


def test_viewer_receive_links_table_has_required_columns():
    table = _receive_links_table()

    assert {"id", "user_id", "target_id", "dl_token", "added_at"} <= set(
        table.columns.keys()
    )


def test_viewer_receive_links_unique_covers_user_and_target():
    table = _receive_links_table()
    wanted = {"user_id", "target_id"}

    unique_constraints = [
        constraint
        for constraint in table.constraints
        if isinstance(constraint, sa.UniqueConstraint)
    ]
    unique_indexes = [index for index in table.indexes if index.unique]

    constraint_matches = any(
        {column.name for column in constraint.columns} == wanted
        for constraint in unique_constraints
    )
    index_matches = any(
        {column.name for column in index.columns} == wanted
        for index in unique_indexes
    )

    assert constraint_matches or index_matches, "(user_id, target_id) の一意制約が無い"


def _unique_constraint_column_names(constraint) -> set[str]:
    names = {column.name for column in constraint.columns}
    if not names:
        names = {str(name) for name in getattr(constraint, "_pending_colargs", ())}
    return names


def test_migration_creates_viewer_receive_links_with_composite_unique(monkeypatch):
    alembic_config = Config(str(REPOSITORY_ROOT / "backend" / "alembic.ini"))
    alembic_config.set_main_option(
        "script_location",
        str(REPOSITORY_ROOT / "backend" / "alembic"),
    )
    script_directory = ScriptDirectory.from_config(alembic_config)

    revision = None
    for candidate in script_directory.walk_revisions():
        # 名前を down_revision に持つだけの merge の migration（merge_receive_pity_001）は表を作らないので飛ばす
        text = Path(candidate.path).read_text(encoding="utf-8")
        if "create_table" in text and TABLE_NAME in text:
            revision = candidate
            break
    if revision is None:
        pytest.fail(f"{TABLE_NAME} を作る migration が無い")

    created_tables: list[tuple[str, tuple]] = []
    explicit_constraints: list[tuple[str, tuple]] = []
    created_indexes: list[tuple[str, tuple, bool]] = []

    def record_create_table(name, *args, **kwargs):
        created_tables.append((name, args))

    def record_create_unique_constraint(constraint_name, table_name, columns, **kwargs):
        explicit_constraints.append((table_name, tuple(columns)))

    def record_create_index(index_name, table_name, columns, unique=False, **kwargs):
        created_indexes.append((table_name, tuple(columns), unique))

    monkeypatch.setattr(op, "create_table", record_create_table)
    monkeypatch.setattr(op, "create_unique_constraint", record_create_unique_constraint)
    monkeypatch.setattr(op, "create_index", record_create_index)
    monkeypatch.setattr(op, "create_foreign_key", lambda *args, **kwargs: None)
    monkeypatch.setattr(op, "execute", lambda *args, **kwargs: None)
    monkeypatch.setattr(op, "f", lambda name: name)

    revision.module.upgrade()

    matching = [args for name, args in created_tables if name == TABLE_NAME]
    assert len(matching) == 1, f"migration が {TABLE_NAME} を 1 回だけ作っていない"

    table_args = matching[0]
    inline_unique = [
        arg for arg in table_args if isinstance(arg, sa.UniqueConstraint)
    ]
    composite_inline = any(
        _unique_constraint_column_names(constraint) == {"user_id", "target_id"}
        for constraint in inline_unique
    )
    composite_explicit = any(
        table_name == TABLE_NAME and set(columns) == {"user_id", "target_id"}
        for table_name, columns in explicit_constraints
    )
    composite_index = any(
        table_name == TABLE_NAME
        and unique
        and set(columns) == {"user_id", "target_id"}
        for table_name, columns, unique in created_indexes
    )

    assert composite_inline or composite_explicit or composite_index, (
        "(user_id, target_id) の一意制約が migration に無い"
    )


async def test_receive_links_post_without_login_returns_401(
    client: AsyncClient,
    test_target: Target,
):
    response = await client.post(
        RECEIVE_LINKS_URL,
        json={"link": test_target.dl_token},
    )

    assert response.status_code == 401


async def test_receive_links_valid_token_creates_one_row_with_201(
    client: AsyncClient,
    db_session: AsyncSession,
    test_user: User,
    test_user_token: str,
    test_target: Target,
):
    response = await _post_link(client, test_user_token, test_target.dl_token)

    assert response.status_code == 201
    data = response.json()
    assert isinstance(data["id"], int)
    assert data["target_id"] == test_target.id
    assert data["project_name"] == "Test Project"
    assert data["streamer_name"] == "testuser"
    assert data["target_name"] == "Viewer1"
    assert await _count_rows(db_session, test_user.id) == 1


async def test_receive_links_full_receive_url_creates_row_with_201(
    client: AsyncClient,
    db_session: AsyncSession,
    test_user: User,
    test_user_token: str,
    test_target: Target,
):
    link = f"https://gacha.example.com/dl/{test_target.dl_token}"

    response = await _post_link(client, test_user_token, link)

    assert response.status_code == 201
    assert response.json()["target_id"] == test_target.id
    assert await _count_rows(db_session, test_user.id) == 1


async def test_receive_links_repeat_returns_200_with_same_row(
    client: AsyncClient,
    db_session: AsyncSession,
    test_user: User,
    test_user_token: str,
    test_target: Target,
):
    first = await _post_link(client, test_user_token, test_target.dl_token)
    assert first.status_code == 201

    second = await _post_link(client, test_user_token, test_target.dl_token)

    assert second.status_code == 200
    assert second.json()["id"] == first.json()["id"]
    assert await _count_rows(db_session, test_user.id) == 1


async def test_receive_links_invalid_token_returns_404_without_adding_row(
    client: AsyncClient,
    db_session: AsyncSession,
    test_user: User,
    test_user_token: str,
    test_target: Target,
):
    valid = await _post_link(client, test_user_token, test_target.dl_token)
    assert valid.status_code == 201

    response = await _post_link(
        client,
        test_user_token,
        "example-invalid-dl-token",
    )

    assert response.status_code == 404
    assert await _count_rows(db_session, test_user.id) == 1


async def test_receive_links_archived_target_returns_404_without_adding_row(
    client: AsyncClient,
    db_session: AsyncSession,
    test_user: User,
    test_user_token: str,
    test_target: Target,
    test_archived_target: Target,
):
    valid = await _post_link(client, test_user_token, test_target.dl_token)
    assert valid.status_code == 201

    response = await _post_link(
        client,
        test_user_token,
        test_archived_target.dl_token,
    )

    assert response.status_code == 404
    assert await _count_rows(db_session, test_user.id) == 1


async def test_receive_links_same_link_can_be_added_by_two_users(
    client: AsyncClient,
    db_session: AsyncSession,
    test_user: User,
    test_user_token: str,
    test_other_user: User,
    test_other_user_token: str,
    test_target: Target,
):
    first = await _post_link(client, test_user_token, test_target.dl_token)
    assert first.status_code == 201

    second = await _post_link(client, test_other_user_token, test_target.dl_token)

    assert second.status_code == 201
    assert second.json()["id"] != first.json()["id"]
    assert await _count_rows(db_session, test_user.id) == 1
    assert await _count_rows(db_session, test_other_user.id) == 1


@pytest.fixture
def no_download_rate_limit(monkeypatch: pytest.MonkeyPatch):
    async def allow_request(*args, **kwargs):
        return None

    monkeypatch.setattr(download_router, "check_rate_limit", allow_request)


async def test_public_receive_page_stays_available_without_login(
    client: AsyncClient,
    test_user_token: str,
    test_target: Target,
    no_download_rate_limit,
):
    created = await _post_link(client, test_user_token, test_target.dl_token)
    assert created.status_code == 201

    response = await client.get(f"/api/download/{test_target.dl_token}/info")

    assert response.status_code == 200
