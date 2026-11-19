"""Tests for deleting a receive-link owned by the logged-in user."""

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.main import app
from app.models.distribution import Distribution


async def _delete_my_link(client, token: str, distribution_id: int):
    delete_route_exists = any(
        getattr(route, "path", "").startswith("/api/my-links/{")
        and getattr(route, "path", "").endswith("}")
        and "DELETE" in getattr(route, "methods", set())
        for route in app.routes
    )
    assert delete_route_exists
    return await client.delete(
        f"/api/my-links/{distribution_id}",
        headers={"Authorization": f"Bearer {token}"},
    )


async def _create_distribution(db_session: AsyncSession, target) -> Distribution:
    distribution = Distribution(
        project_id=target.project_id,
        target_id=target.id,
        download_token=target.dl_token,
        file_ids=[],
    )
    db_session.add(distribution)
    await db_session.commit()
    await db_session.refresh(distribution)
    return distribution


async def test_delete_my_link_own_distribution_returns_empty_204(
    client,
    db_session: AsyncSession,
    test_target,
    test_user_token: str,
):
    distribution = await _create_distribution(db_session, test_target)

    response = await _delete_my_link(client, test_user_token, distribution.id)

    assert response.status_code == 204
    assert response.content == b""
    result = await db_session.execute(
        select(Distribution).where(Distribution.id == distribution.id)
    )
    assert result.scalar_one_or_none() is None


async def test_delete_my_link_foreign_distribution_returns_404(
    client,
    db_session: AsyncSession,
    test_target,
    test_other_user_token: str,
):
    distribution = await _create_distribution(db_session, test_target)

    response = await _delete_my_link(client, test_other_user_token, distribution.id)

    assert response.status_code == 404
    result = await db_session.execute(
        select(Distribution).where(Distribution.id == distribution.id)
    )
    assert result.scalar_one_or_none() is not None


async def test_delete_my_link_missing_distribution_returns_404(
    client,
    test_user_token: str,
):
    response = await _delete_my_link(client, test_user_token, 999999)

    assert response.status_code == 404
