"""Behavior contract for the logged-in viewer's receive-link list."""

from datetime import datetime, timedelta, timezone

from httpx import AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.receive_link import ViewerReceiveLink
from app.models.target import Target
from app.models.user import User


RECEIVE_LINKS_URL = "/api/me/receive-links"
RESPONSE_FIELDS = {
    "id",
    "project_name",
    "streamer_name",
    "target_name",
    "file_count",
    "dl_url",
    "status",
}


def _auth_headers(token: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {token}"}


async def _post_link(client: AsyncClient, token: str, target: Target):
    return await client.post(
        RECEIVE_LINKS_URL,
        json={"link": f"/dl/{target.dl_token}"},
        headers=_auth_headers(token),
    )


async def _add_receive_link(
    db_session: AsyncSession,
    user: User,
    target: Target,
    *,
    added_at: datetime | None = None,
) -> ViewerReceiveLink:
    receive_link = ViewerReceiveLink(
        user_id=user.id,
        target_id=target.id,
        dl_token=target.dl_token,
        added_at=added_at or datetime.now(timezone.utc),
    )
    db_session.add(receive_link)
    await db_session.commit()
    await db_session.refresh(receive_link)
    return receive_link


async def _get_receive_links(client: AsyncClient, token: str):
    return await client.get(RECEIVE_LINKS_URL, headers=_auth_headers(token))


async def test_receive_links_get_two_rows_returns_newest_first_ok(
    client: AsyncClient,
    db_session: AsyncSession,
    test_user: User,
    test_user_token: str,
    test_target: Target,
    test_target2: Target,
):
    first = await _post_link(client, test_user_token, test_target)
    second = await _post_link(client, test_user_token, test_target2)
    assert first.status_code == 201
    assert second.status_code == 201

    response = await _get_receive_links(client, test_user_token)

    assert response.status_code == 200
    data = response.json()
    assert [item["id"] for item in data] == [
        second.json()["id"],
        first.json()["id"],
    ]
    assert all(item["status"] == "ok" for item in data)
    assert all(item["dl_url"] is not None for item in data)


async def test_receive_links_get_rotated_token_nulls_url_and_file_count(
    client: AsyncClient,
    db_session: AsyncSession,
    test_user: User,
    test_user_token: str,
    test_project,
    test_target: Target,
    test_target2: Target,
):
    first = await _post_link(client, test_user_token, test_target)
    second = await _post_link(client, test_user_token, test_target2)
    assert first.status_code == 201
    assert second.status_code == 201

    rotate = await client.post(
        f"/api/projects/{test_project.id}/targets/{test_target.id}/rotate-token",
        headers=_auth_headers(test_user_token),
    )
    assert rotate.status_code == 200

    response = await _get_receive_links(client, test_user_token)

    assert response.status_code == 200
    data = response.json()
    by_id = {item["id"]: item for item in data}
    assert by_id[first.json()["id"]]["status"] == "rotated"
    assert by_id[first.json()["id"]]["dl_url"] is None
    assert by_id[first.json()["id"]]["file_count"] is None
    assert by_id[second.json()["id"]]["status"] == "ok"


async def test_receive_links_get_archived_listener_nulls_url_and_file_count(
    client: AsyncClient,
    db_session: AsyncSession,
    test_user: User,
    test_user_token: str,
    test_target: Target,
):
    receive_link = await _add_receive_link(db_session, test_user, test_target)
    test_target.is_archived = True
    await db_session.commit()

    response = await _get_receive_links(client, test_user_token)

    assert response.status_code == 200
    data = response.json()
    assert len(data) == 1
    assert data[0]["id"] == receive_link.id
    assert data[0]["status"] == "archived"
    assert data[0]["dl_url"] is None
    assert data[0]["file_count"] is None


async def test_receive_links_get_without_login_returns_401(
    client: AsyncClient,
):
    response = await client.get(RECEIVE_LINKS_URL)

    assert response.status_code == 401


async def test_receive_links_get_empty_returns_empty_list(
    client: AsyncClient,
    test_user_token: str,
):
    response = await _get_receive_links(client, test_user_token)

    assert response.status_code == 200
    assert response.json() == []


async def test_receive_links_get_returns_only_current_user_rows(
    client: AsyncClient,
    db_session: AsyncSession,
    test_user: User,
    test_user_token: str,
    test_other_user: User,
    test_target: Target,
):
    own_link = await _add_receive_link(db_session, test_user, test_target)
    other_link = await _add_receive_link(db_session, test_other_user, test_target)

    response = await _get_receive_links(client, test_user_token)

    assert response.status_code == 200
    data = response.json()
    assert [item["id"] for item in data] == [own_link.id]
    assert other_link.id not in {item["id"] for item in data}


async def test_receive_links_get_order_is_added_at_desc(
    client: AsyncClient,
    db_session: AsyncSession,
    test_user: User,
    test_user_token: str,
    test_target: Target,
    test_target2: Target,
):
    now = datetime.now(timezone.utc)
    older = await _add_receive_link(
        db_session,
        test_user,
        test_target,
        added_at=now - timedelta(minutes=5),
    )
    newer = await _add_receive_link(
        db_session,
        test_user,
        test_target2,
        added_at=now,
    )

    response = await _get_receive_links(client, test_user_token)

    assert response.status_code == 200
    assert [item["id"] for item in response.json()] == [newer.id, older.id]


async def test_receive_links_get_item_has_exact_response_fields(
    client: AsyncClient,
    db_session: AsyncSession,
    test_user: User,
    test_user_token: str,
    test_target: Target,
):
    receive_link = await _add_receive_link(db_session, test_user, test_target)

    response = await _get_receive_links(client, test_user_token)

    assert response.status_code == 200
    data = response.json()
    assert len(data) == 1
    assert data[0]["id"] == receive_link.id
    assert set(data[0]) == RESPONSE_FIELDS


async def test_receive_links_get_ok_file_count_matches_receive_page(
    client: AsyncClient,
    db_session: AsyncSession,
    test_user: User,
    test_user_token: str,
    test_target: Target,
    test_file,
):
    receive_link = await _add_receive_link(db_session, test_user, test_target)
    test_target.common_files = [test_file.id]
    await db_session.commit()

    response = await _get_receive_links(client, test_user_token)
    receive_page = await client.get(f"/api/dl/{test_target.dl_token}")

    assert response.status_code == 200
    assert receive_page.status_code == 200
    item = next(
        entry for entry in response.json() if entry["id"] == receive_link.id
    )
    assert item["file_count"] == receive_page.json()["total_files"]
