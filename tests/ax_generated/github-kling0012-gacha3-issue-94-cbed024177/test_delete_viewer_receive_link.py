"""Tests for deleting a viewer receive link owned by the caller."""

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.main import app
from app.models.receive_link import ViewerReceiveLink
from app.models.target import Target


RECEIVE_LINKS_URL = "/api/me/receive-links"


def _delete_route_is_declared() -> bool:
    for route in app.routes:
        path = getattr(route, "path", "")
        tail = path.removeprefix(RECEIVE_LINKS_URL)
        if (
            tail.startswith("/")
            and tail.endswith("}")
            and "/" not in tail[1:]
            and "DELETE" in getattr(route, "methods", set())
        ):
            return True
    return False


def _auth_headers(token: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {token}"}


async def _create_receive_link(
    db_session: AsyncSession,
    user_id: int,
    target: Target,
) -> ViewerReceiveLink:
    receive_link = ViewerReceiveLink(
        user_id=user_id,
        target_id=target.id,
        dl_token=target.dl_token,
    )
    db_session.add(receive_link)
    await db_session.commit()
    await db_session.refresh(receive_link)
    return receive_link


async def _delete_receive_link(client, token: str | None, receive_link_id: int):
    assert _delete_route_is_declared(), "DELETE receive-link route is not implemented"
    return await client.delete(
        f"{RECEIVE_LINKS_URL}/{receive_link_id}",
        headers=_auth_headers(token) if token is not None else {},
    )


async def _get_receive_link(db_session: AsyncSession, receive_link_id: int):
    result = await db_session.execute(
        select(ViewerReceiveLink).where(ViewerReceiveLink.id == receive_link_id)
    )
    return result.scalar_one_or_none()


def _row_state(receive_link: ViewerReceiveLink) -> tuple:
    return (
        receive_link.id,
        receive_link.user_id,
        receive_link.target_id,
        receive_link.dl_token,
        receive_link.added_at,
    )


async def test_delete_receive_link_own_row_returns_204_and_deletes_row(
    client,
    db_session: AsyncSession,
    test_user,
    test_user_token: str,
    test_target: Target,
):
    receive_link = await _create_receive_link(
        db_session,
        test_user.id,
        test_target,
    )

    response = await _delete_receive_link(
        client,
        test_user_token,
        receive_link.id,
    )

    assert response.status_code == 204
    assert response.content == b""
    assert await _get_receive_link(db_session, receive_link.id) is None


async def test_delete_receive_link_other_users_row_returns_404_and_preserves_row(
    client,
    db_session: AsyncSession,
    test_user,
    test_other_user_token: str,
    test_target: Target,
):
    receive_link = await _create_receive_link(
        db_session,
        test_user.id,
        test_target,
    )
    page_before = (await client.get(f"/api/dl/{test_target.dl_token}")).json()

    response = await _delete_receive_link(
        client,
        test_other_user_token,
        receive_link.id,
    )
    page_after = (await client.get(f"/api/dl/{test_target.dl_token}")).json()
    stored_link = await _get_receive_link(db_session, receive_link.id)

    assert response.status_code == 404
    assert stored_link is not None
    assert _row_state(stored_link) == _row_state(receive_link)
    assert page_after == page_before


async def test_delete_receive_link_missing_id_returns_404_and_preserves_row(
    client,
    db_session: AsyncSession,
    test_user,
    test_user_token: str,
    test_target: Target,
):
    receive_link = await _create_receive_link(
        db_session,
        test_user.id,
        test_target,
    )

    response = await _delete_receive_link(
        client,
        test_user_token,
        receive_link.id + 999999,
    )
    stored_link = await _get_receive_link(db_session, receive_link.id)

    assert response.status_code == 404
    assert stored_link is not None
    assert _row_state(stored_link) == _row_state(receive_link)


async def test_delete_receive_link_without_login_returns_401(
    client,
    db_session: AsyncSession,
    test_user,
    test_target: Target,
):
    receive_link = await _create_receive_link(
        db_session,
        test_user.id,
        test_target,
    )

    response = await _delete_receive_link(
        client,
        None,
        receive_link.id,
    )
    stored_link = await _get_receive_link(db_session, receive_link.id)

    assert response.status_code == 401
    assert stored_link is not None
