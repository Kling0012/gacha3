"""Behavior contract for the logged-in user's received download links.

The implementation entry point is ``GET /api/my-links`` (Bearer auth).
Each row is derived from a Distribution joined to its Target, Project and
project owner (streamer), and is returned only when the project belongs to
the logged-in user.
"""

from httpx import AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.distribution import Distribution
from app.models.project import Project
from app.models.target import Target


LINKS_URL = "/api/my-links"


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


async def _add_distribution(
    db_session: AsyncSession,
    project: Project,
    target: Target,
    download_token: str,
    file_ids: list[int],
) -> Distribution:
    distribution = Distribution(
        project_id=project.id,
        target_id=target.id,
        download_token=download_token,
        file_ids=file_ids,
    )
    db_session.add(distribution)
    await db_session.commit()
    await db_session.refresh(distribution)
    return distribution


def _find_item(data: dict, distribution_id: int) -> dict:
    return next(
        item for item in data["items"] if item["id"] == distribution_id
    )


async def test_my_links_valid_token_returns_link_fields(
    client: AsyncClient,
    db_session: AsyncSession,
    test_user_token: str,
    test_project: Project,
    test_target: Target,
    test_file,
):
    """A row whose stored token still matches is returned with a usable URL."""
    distribution = await _add_distribution(
        db_session,
        test_project,
        test_target,
        test_target.dl_token,
        [test_file.id],
    )

    response = await client.get(LINKS_URL, headers=_auth_headers(test_user_token))

    assert response.status_code == 200
    data = response.json()
    assert data["total"] == 1
    item = _find_item(data, distribution.id)
    assert item["id"] == distribution.id
    assert item["project_name"] == "Test Project"
    assert item["streamer_name"] == "testuser"
    assert item["target_name"] == "Viewer1"
    assert item["file_count"] == 1
    assert item["url"] == f"/dl/{test_target.dl_token}"
    assert item["status"] == "valid"


async def test_my_links_rotated_token_reports_rotated_status(
    client: AsyncClient,
    db_session: AsyncSession,
    test_user_token: str,
    test_project: Project,
    test_target: Target,
    test_file,
):
    """A stored token that no longer matches the target is reported as rotated."""
    distribution = await _add_distribution(
        db_session,
        test_project,
        test_target,
        "example-old-download-token",
        [test_file.id],
    )

    response = await client.get(LINKS_URL, headers=_auth_headers(test_user_token))

    assert response.status_code == 200
    item = _find_item(response.json(), distribution.id)
    assert item["status"] == "rotated"


async def test_my_links_rotated_token_nulls_url_and_file_count(
    client: AsyncClient,
    db_session: AsyncSession,
    test_user_token: str,
    test_project: Project,
    test_target: Target,
    test_file,
):
    """Acceptance: rotating the streamer's token invalidates the row's URL."""
    distribution = await _add_distribution(
        db_session,
        test_project,
        test_target,
        "example-old-download-token",
        [test_file.id],
    )

    response = await client.get(LINKS_URL, headers=_auth_headers(test_user_token))

    assert response.status_code == 200
    item = _find_item(response.json(), distribution.id)
    assert item["url"] is None
    assert item["file_count"] is None


async def test_my_links_archived_listener_reports_archived_status(
    client: AsyncClient,
    db_session: AsyncSession,
    test_user_token: str,
    test_project: Project,
    test_archived_target: Target,
    test_file,
):
    """An archived listener is reported as archived even if the token matches."""
    distribution = await _add_distribution(
        db_session,
        test_project,
        test_archived_target,
        test_archived_target.dl_token,
        [test_file.id],
    )

    response = await client.get(LINKS_URL, headers=_auth_headers(test_user_token))

    assert response.status_code == 200
    item = _find_item(response.json(), distribution.id)
    assert item["status"] == "archived"


async def test_my_links_archived_listener_nulls_url_and_file_count(
    client: AsyncClient,
    db_session: AsyncSession,
    test_user_token: str,
    test_project: Project,
    test_archived_target: Target,
    test_file,
):
    """An archived listener's URL and file count are nulled."""
    distribution = await _add_distribution(
        db_session,
        test_project,
        test_archived_target,
        test_archived_target.dl_token,
        [test_file.id],
    )

    response = await client.get(LINKS_URL, headers=_auth_headers(test_user_token))

    assert response.status_code == 200
    item = _find_item(response.json(), distribution.id)
    assert item["url"] is None
    assert item["file_count"] is None


async def test_my_links_never_returns_other_users_rows(
    client: AsyncClient,
    db_session: AsyncSession,
    test_user_token: str,
    test_project: Project,
    test_target: Target,
    test_file,
    test_other_project: Project,
):
    """Rows whose project belongs to another user are never returned."""
    await _add_distribution(
        db_session,
        test_project,
        test_target,
        test_target.dl_token,
        [test_file.id],
    )
    other_target = await _add_target(
        db_session,
        test_other_project,
        "OtherViewer",
        "example-other-listener-token",
    )
    await _add_distribution(
        db_session,
        test_other_project,
        other_target,
        other_target.dl_token,
        [],
    )

    response = await client.get(LINKS_URL, headers=_auth_headers(test_user_token))

    assert response.status_code == 200
    data = response.json()
    assert [item["target_name"] for item in data["items"]] == ["Viewer1"]
    assert all(item["target_name"] != "OtherViewer" for item in data["items"])


async def test_my_links_without_authentication_returns_401(
    client: AsyncClient,
):
    """The endpoint is not available without a logged-in user."""
    response = await client.get(LINKS_URL)

    assert response.status_code == 401


async def test_my_links_returns_empty_list_when_user_has_no_links(
    client: AsyncClient,
    test_user_token: str,
):
    """A logged-in user without rows gets an empty list response."""
    response = await client.get(LINKS_URL, headers=_auth_headers(test_user_token))

    assert response.status_code == 200
    assert response.json() == {"items": [], "total": 0}
