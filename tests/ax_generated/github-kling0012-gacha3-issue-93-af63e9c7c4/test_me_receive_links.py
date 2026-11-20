"""Behavior contract for the viewer's own receive-link list (issue #93).

Implementation entry point: ``GET /api/me/receive-links`` (Bearer auth).
Each row comes from ``viewer_receive_links`` for the logged-in user and is
returned newest-first with ``status`` derived from the current target token
and archive state.
"""

from datetime import datetime, timedelta, timezone

from httpx import AsyncClient
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.project import Project
from app.models.receive_link import ViewerReceiveLink
from app.models.target import Target
from app.models.user import User
from app.services.target import get_target_dl_page_data


RECEIVE_LINKS_URL = "/api/me/receive-links"


def _auth_headers(token: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {token}"}


async def _post_link(client: AsyncClient, token: str, link: str) -> dict:
    response = await client.post(
        RECEIVE_LINKS_URL,
        json={"link": link},
        headers=_auth_headers(token),
    )
    assert response.status_code == 201, response.text
    return response.json()


async def _get_links(client: AsyncClient, token: str) -> list[dict]:
    response = await client.get(
        RECEIVE_LINKS_URL,
        headers=_auth_headers(token),
    )
    assert response.status_code == 200, response.text
    data = response.json()
    assert isinstance(data, list), f"応答は配列であるべき: {data!r}"
    return data


def _item(rows: list[dict], receive_link_id: int) -> dict:
    return next(row for row in rows if row["id"] == receive_link_id)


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


async def _add_receive_link_row(
    db_session: AsyncSession,
    user_id: int,
    target_id: int,
    dl_token: str,
) -> ViewerReceiveLink:
    row = ViewerReceiveLink(
        user_id=user_id,
        target_id=target_id,
        dl_token=dl_token,
    )
    db_session.add(row)
    await db_session.commit()
    await db_session.refresh(row)
    return row


async def test_get_receive_links_without_login_returns_401(
    client: AsyncClient,
):
    """ログインしていない利用者には一覧を返さない。"""
    response = await client.get(RECEIVE_LINKS_URL)

    assert response.status_code == 401


async def test_get_receive_links_with_no_rows_returns_empty_list(
    client: AsyncClient,
    test_user_token: str,
):
    """行が無い利用者には空の配列を返す。"""
    response = await client.get(
        RECEIVE_LINKS_URL,
        headers=_auth_headers(test_user_token),
    )

    assert response.status_code == 200
    assert response.json() == []


async def test_get_receive_links_returns_only_current_users_rows(
    client: AsyncClient,
    db_session: AsyncSession,
    test_user_token: str,
    test_other_user: User,
    test_other_user_token: str,
    test_project: Project,
    test_target: Target,
    test_other_project: Project,
):
    """他人が追加した受け取りリンクは一覧に混ぜない。"""
    own = await _post_link(client, test_user_token, test_target.dl_token)

    other_target = await _add_target(
        db_session,
        test_other_project,
        "OtherViewer",
        "example-other-listener-token",
    )
    other = await _post_link(
        client,
        test_other_user_token,
        other_target.dl_token,
    )

    own_rows = await _get_links(client, test_user_token)
    other_rows = await _get_links(client, test_other_user_token)

    assert [row["id"] for row in own_rows] == [own["id"]]
    assert all(row["id"] != other["id"] for row in own_rows)
    assert all(row["target_name"] != "OtherViewer" for row in own_rows)
    assert [row["id"] for row in other_rows] == [other["id"]]
    assert all(row["id"] != own["id"] for row in other_rows)


async def test_get_receive_links_returns_rows_newest_first(
    client: AsyncClient,
    db_session: AsyncSession,
    test_user_token: str,
    test_target: Target,
    test_target2: Target,
):
    """後から追加した行を先に返す。"""
    first = await _post_link(client, test_user_token, test_target.dl_token)
    second = await _post_link(client, test_user_token, test_target2.dl_token)

    result = await db_session.execute(
        select(ViewerReceiveLink).order_by(ViewerReceiveLink.id)
    )
    stored = list(result.scalars().all())
    first_row = next(row for row in stored if row.id == first["id"])
    second_row = next(row for row in stored if row.id == second["id"])
    now = datetime.now(timezone.utc)
    first_row.added_at = now - timedelta(hours=1)
    second_row.added_at = now
    await db_session.commit()

    listed = await _get_links(client, test_user_token)

    assert [row["id"] for row in listed] == [second["id"], first["id"]]


async def test_get_receive_links_ok_row_has_url_file_count_and_contract_fields(
    client: AsyncClient,
    db_session: AsyncSession,
    test_user_token: str,
    test_target: Target,
    test_file,
):
    """現在のトークンと一致する行は ok・URL 付きで、件数は受け取りページと同じ。"""
    test_target.common_files = [test_file.id]
    await db_session.commit()

    created = await _post_link(client, test_user_token, test_target.dl_token)
    listed = await _get_links(client, test_user_token)
    item = _item(listed, created["id"])

    page = await get_target_dl_page_data(db_session, test_target.dl_token)

    assert set(item) == {
        "id",
        "project_name",
        "streamer_name",
        "target_name",
        "file_count",
        "dl_url",
        "status",
    }
    assert item["project_name"] == "Test Project"
    assert item["streamer_name"] == "testuser"
    assert item["target_name"] == "Viewer1"
    assert item["status"] == "ok"
    assert item["dl_url"] == f"/dl/{test_target.dl_token}"
    assert item["file_count"] == page["total_files"] == 1


async def test_get_receive_links_ok_row_with_no_files_reports_zero(
    client: AsyncClient,
    test_user_token: str,
    test_target: Target,
):
    """ファイルが 0 件でも ok なら file_count は null ではなく 0。"""
    created = await _post_link(client, test_user_token, test_target.dl_token)

    listed = await _get_links(client, test_user_token)
    item = _item(listed, created["id"])

    assert item["status"] == "ok"
    assert item["dl_url"] == f"/dl/{test_target.dl_token}"
    assert item["file_count"] == 0


async def test_get_receive_links_after_token_rotation_returns_rotated_with_nulls(
    client: AsyncClient,
    test_user_token: str,
    test_project: Project,
    test_target: Target,
    test_target2: Target,
):
    """配信者が rotate-token すると、その行だけ rotated になり URL と件数が null。"""
    first = await _post_link(client, test_user_token, test_target.dl_token)
    second = await _post_link(client, test_user_token, test_target2.dl_token)

    before = await _get_links(client, test_user_token)
    assert _item(before, first["id"])["status"] == "ok"
    assert _item(before, second["id"])["status"] == "ok"

    rotated = await client.post(
        f"/api/projects/{test_project.id}/targets/{test_target.id}/rotate-token",
        headers=_auth_headers(test_user_token),
    )
    assert rotated.status_code == 200, rotated.text

    after = await _get_links(client, test_user_token)
    rotated_item = _item(after, first["id"])
    untouched_item = _item(after, second["id"])

    assert rotated_item["status"] == "rotated"
    assert rotated_item["dl_url"] is None
    assert rotated_item["file_count"] is None
    assert untouched_item["status"] == "ok"
    assert untouched_item["dl_url"] == f"/dl/{test_target2.dl_token}"


async def test_get_receive_links_archived_listener_returns_archived_status(
    client: AsyncClient,
    db_session: AsyncSession,
    test_user: User,
    test_user_token: str,
    test_archived_target: Target,
):
    """リスナーがアーカイブ済みなら、トークン不一致でも archived を優先する。"""
    row = await _add_receive_link_row(
        db_session,
        test_user.id,
        test_archived_target.id,
        "example-stale-token",
    )

    listed = await _get_links(client, test_user_token)
    item = _item(listed, row.id)

    assert item["status"] == "archived"


async def test_get_receive_links_archived_listener_nulls_url_and_file_count(
    client: AsyncClient,
    db_session: AsyncSession,
    test_user: User,
    test_user_token: str,
    test_archived_target: Target,
):
    """アーカイブ済みの行は URL と件数を null にする。"""
    row = await _add_receive_link_row(
        db_session,
        test_user.id,
        test_archived_target.id,
        test_archived_target.dl_token,
    )

    listed = await _get_links(client, test_user_token)
    item = _item(listed, row.id)

    assert item["dl_url"] is None
    assert item["file_count"] is None


async def test_get_receive_links_does_not_modify_existing_rows(
    client: AsyncClient,
    db_session: AsyncSession,
    test_user: User,
    test_user_token: str,
    test_target: Target,
):
    """一覧の取得は既存の受け取りリンク行を変更しない。"""
    created = await _post_link(client, test_user_token, test_target.dl_token)

    before = (
        await db_session.execute(
            select(ViewerReceiveLink).where(ViewerReceiveLink.id == created["id"])
        )
    ).scalar_one()
    snapshot = (
        before.user_id,
        before.target_id,
        before.dl_token,
        before.added_at,
    )

    await _get_links(client, test_user_token)

    db_session.expire_all()
    after = (
        await db_session.execute(
            select(ViewerReceiveLink).where(ViewerReceiveLink.id == created["id"])
        )
    ).scalar_one()
    assert (
        after.user_id,
        after.target_id,
        after.dl_token,
        after.added_at,
    ) == snapshot
