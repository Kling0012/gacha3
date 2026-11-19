"""視聴者の受け取りリンク登録（POST /api/receive-links）の振る舞いの約束。

実装の入口:
- テーブル ``viewer_receive_links``（``app.database.Base.metadata`` に載るモデル）
- ログイン必須の ``POST /api/receive-links``（Bearer 認証、body は ``{"receive_link": ...}``）
- Alembic の head リビジョンが ``viewer_receive_links`` を作る

境界:
- 未ログインは 401、無効・無効化されたリンクは 404、重複登録は 200 で行を増やさない
- 既存の公開受け取りページ ``GET /api/download/{dl_token}/info`` はログイン不要のまま
"""

from pathlib import Path

import pytest
from alembic import op
from alembic.config import Config
from alembic.script import ScriptDirectory
from httpx import AsyncClient
from sqlalchemy import UniqueConstraint, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.database import Base
from app.models.target import Target
from app.routers import download as download_router


REPOSITORY_ROOT = Path(__file__).resolve().parents[3]
TABLE_NAME = "viewer_receive_links"
REGISTER_URL = "/api/receive-links"


def receive_links_table():
    table = Base.metadata.tables.get(TABLE_NAME)
    if table is None:
        pytest.fail(f"{TABLE_NAME} table is not implemented")
    return table


def auth_headers(token: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {token}"}


async def registered_rows(db_session: AsyncSession) -> list:
    result = await db_session.execute(select(receive_links_table()))
    return list(result.all())


@pytest.fixture
def no_download_rate_limit(monkeypatch: pytest.MonkeyPatch):
    async def allow_request(*args, **kwargs):
        return None

    monkeypatch.setattr(download_router, "check_rate_limit", allow_request)


def test_viewer_receive_links_table_enforces_user_target_uniqueness(db_session):
    table = receive_links_table()
    unique_column_sets = [
        tuple(sorted(column.name for column in constraint.columns))
        for constraint in table.constraints
        if isinstance(constraint, UniqueConstraint)
    ]
    unique_column_sets += [
        tuple(sorted(column.name for column in index.columns))
        for index in table.indexes
        if index.unique
    ]

    assert ("target_id", "user_id") in unique_column_sets


async def test_viewer_receive_links_duplicate_user_target_raises_integrity_error(
    db_session: AsyncSession,
    test_user,
    test_target: Target,
):
    table = receive_links_table()
    await db_session.execute(
        table.insert().values(user_id=test_user.id, target_id=test_target.id)
    )
    await db_session.commit()

    with pytest.raises(IntegrityError):
        await db_session.execute(
            table.insert().values(user_id=test_user.id, target_id=test_target.id)
        )
        await db_session.commit()


def test_migration_head_creates_viewer_receive_links_table(monkeypatch: pytest.MonkeyPatch):
    alembic_config = Config(str(REPOSITORY_ROOT / "backend" / "alembic.ini"))
    alembic_config.set_main_option(
        "script_location",
        str(REPOSITORY_ROOT / "backend" / "alembic"),
    )
    script_directory = ScriptDirectory.from_config(alembic_config)
    created_tables = []

    def record_create_table(table_name, *columns, **kwargs):
        created_tables.append(table_name)

    monkeypatch.setattr(op, "create_table", record_create_table)
    for operation_name in vars(op):
        if not operation_name.startswith("_") and operation_name != "create_table":
            monkeypatch.setattr(op, operation_name, lambda *args, **kwargs: None)
    monkeypatch.setattr(op, "f", lambda name: name)
    for head in script_directory.get_heads():
        script_directory.revision_map.get_revision(head).module.upgrade()

    assert TABLE_NAME in created_tables


async def test_register_receive_link_with_token_returns_201(
    client: AsyncClient,
    test_user_token: str,
    test_target: Target,
):
    response = await client.post(
        REGISTER_URL,
        json={"receive_link": test_target.dl_token},
        headers=auth_headers(test_user_token),
    )

    assert response.status_code == 201


async def test_register_receive_link_with_url_returns_201(
    client: AsyncClient,
    test_user_token: str,
    test_target: Target,
):
    response = await client.post(
        REGISTER_URL,
        json={"receive_link": f"https://example.com/dl/{test_target.dl_token}"},
        headers=auth_headers(test_user_token),
    )

    assert response.status_code == 201


async def test_register_receive_link_stores_user_and_target_row(
    client: AsyncClient,
    db_session: AsyncSession,
    test_user,
    test_user_token: str,
    test_target: Target,
):
    response = await client.post(
        REGISTER_URL,
        json={"receive_link": test_target.dl_token},
        headers=auth_headers(test_user_token),
    )
    assert response.status_code == 201

    rows = await registered_rows(db_session)
    assert len(rows) == 1
    stored = rows[0]._mapping
    assert stored["user_id"] == test_user.id
    assert stored["target_id"] == test_target.id


async def test_register_receive_link_twice_returns_200(
    client: AsyncClient,
    test_user_token: str,
    test_target: Target,
):
    payload = {"receive_link": test_target.dl_token}
    first_response = await client.post(
        REGISTER_URL, json=payload, headers=auth_headers(test_user_token)
    )
    assert first_response.status_code == 201

    second_response = await client.post(
        REGISTER_URL, json=payload, headers=auth_headers(test_user_token)
    )

    assert second_response.status_code == 200


async def test_register_receive_link_for_other_user_keeps_their_row(
    client: AsyncClient,
    db_session: AsyncSession,
    test_user_token: str,
    test_other_user_token: str,
    test_target: Target,
):
    payload = {"receive_link": test_target.dl_token}
    await client.post(REGISTER_URL, json=payload, headers=auth_headers(test_user_token))

    response = await client.post(
        REGISTER_URL, json=payload, headers=auth_headers(test_other_user_token)
    )
    assert response.status_code == 201

    rows = await registered_rows(db_session)
    assert len(rows) == 2


async def test_register_receive_link_unknown_token_returns_404(
    client: AsyncClient,
    test_user_token: str,
):
    response = await client.post(
        REGISTER_URL,
        json={"receive_link": "example-unknown-receive-token"},
        headers=auth_headers(test_user_token),
    )

    assert response.status_code == 404


async def test_register_receive_link_archived_target_returns_404(
    client: AsyncClient,
    test_user_token: str,
    test_archived_target: Target,
):
    response = await client.post(
        REGISTER_URL,
        json={"receive_link": test_archived_target.dl_token},
        headers=auth_headers(test_user_token),
    )

    assert response.status_code == 404


async def test_register_receive_link_without_login_returns_401(
    client: AsyncClient,
    test_target: Target,
):
    response = await client.post(
        REGISTER_URL, json={"receive_link": test_target.dl_token}
    )

    assert response.status_code == 401


async def test_public_receive_info_without_login_still_returns_200(
    client: AsyncClient,
    test_target: Target,
    no_download_rate_limit,
):
    response = await client.get(f"/api/download/{test_target.dl_token}/info")

    assert response.status_code == 200
