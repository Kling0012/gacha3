import pytest
from httpx import AsyncClient
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.main import app
from app.models.target import Target


def assert_receive_link_delete_route_is_registered() -> None:
    matching_routes = [
        route
        for route in app.routes
        if "DELETE" in getattr(route, "methods", set())
        and getattr(route, "path_regex", None) is not None
        and route.path_regex.match("/api/receive-links/1")
    ]
    assert matching_routes, "DELETE /api/receive-links/{receive_link_id} must be registered"


@pytest.mark.asyncio
async def test_delete_receive_link_own_target_deletes_row_and_returns_204(
    client: AsyncClient,
    db_session: AsyncSession,
    test_user_token: str,
    test_target: Target,
):
    assert_receive_link_delete_route_is_registered()

    response = await client.delete(
        f"/api/receive-links/{test_target.id}",
        headers={"Authorization": f"Bearer {test_user_token}"},
    )

    assert response.status_code == 204
    assert response.content == b""
    stored_target = await db_session.scalar(
        select(Target).where(Target.id == test_target.id)
    )
    assert stored_target is None


@pytest.mark.asyncio
async def test_delete_receive_link_other_users_target_returns_404_and_keeps_row(
    client: AsyncClient,
    db_session: AsyncSession,
    test_user_token: str,
    test_other_project,
):
    assert_receive_link_delete_route_is_registered()

    other_target = Target(
        project_id=test_other_project.id,
        name="Other user viewer",
        dl_token="example-receive-token",
    )
    db_session.add(other_target)
    await db_session.commit()
    await db_session.refresh(other_target)

    response = await client.delete(
        f"/api/receive-links/{other_target.id}",
        headers={"Authorization": f"Bearer {test_user_token}"},
    )

    assert response.status_code == 404
    stored_target = await db_session.scalar(
        select(Target).where(Target.id == other_target.id)
    )
    assert stored_target is not None


@pytest.mark.asyncio
async def test_delete_receive_link_nonexistent_target_returns_404(
    client: AsyncClient,
    test_user_token: str,
):
    assert_receive_link_delete_route_is_registered()

    response = await client.delete(
        "/api/receive-links/999999",
        headers={"Authorization": f"Bearer {test_user_token}"},
    )

    assert response.status_code == 404
