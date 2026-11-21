"""
Tests for project endpoints (owner-based system).
"""
import pytest
from httpx import AsyncClient
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.user import User
from app.models.project import Project, ProjectStatus
from app.models.target import Target
from app.models.gacha import GachaSet
from app.models.prize_tag import PrizeTag
from app.services.prize_tag import create_tag
from app.services.project import (
    create_project,
    get_project_by_id,
    list_public_projects,
    is_project_owner,
    update_project,
    archive_project,
    delete_project,
    get_user_projects,
    verify_project_access,
)


# ============== Project Service Tests ==============

@pytest.mark.asyncio
async def test_create_project(db_session: AsyncSession, test_user: User):
    """Test creating a new project."""
    project = await create_project(
        db=db_session,
        name="New Project",
        owner_user_id=test_user.id,
        description="Test description",
        is_public=True
    )

    assert project.id is not None
    assert project.name == "New Project"
    assert project.created_by == test_user.id
    assert project.status == ProjectStatus.ACTIVE.value


@pytest.mark.asyncio
async def test_get_project_by_id(db_session: AsyncSession, test_project: Project):
    """Test getting a project by ID."""
    project = await get_project_by_id(db_session, test_project.id)

    assert project is not None
    assert project.id == test_project.id


@pytest.mark.asyncio
async def test_list_public_projects(db_session: AsyncSession, test_project: Project):
    """Test listing public projects."""
    projects, total = await list_public_projects(db_session)

    assert total >= 1
    assert any(p.id == test_project.id for p in projects)


@pytest.mark.asyncio
async def test_list_public_projects_search(db_session: AsyncSession, test_project: Project):
    """Test searching public projects."""
    projects, total = await list_public_projects(db_session, search="Test")

    assert any("Test" in p.name for p in projects)


@pytest.mark.asyncio
async def test_is_project_owner_true(db_session: AsyncSession, test_project: Project, test_user: User):
    """Test owner check returns True for owner."""
    result = await is_project_owner(db_session, test_user.id, test_project.id)

    assert result is True


@pytest.mark.asyncio
async def test_is_project_owner_false(
    db_session: AsyncSession,
    test_project: Project,
    test_other_user: User
):
    """Test owner check returns False for non-owner."""
    result = await is_project_owner(db_session, test_other_user.id, test_project.id)

    assert result is False


@pytest.mark.asyncio
async def test_get_user_projects(db_session: AsyncSession, test_user: User, test_project: Project):
    """Test getting user's own projects."""
    projects = await get_user_projects(db_session, test_user.id)

    assert len(projects) >= 1
    assert any(p.id == test_project.id for p in projects)


@pytest.mark.asyncio
async def test_update_project(db_session: AsyncSession, test_project: Project, test_user: User):
    """Test updating a project."""
    updated = await update_project(
        db=db_session,
        project_id=test_project.id,
        user_id=test_user.id,
        name="Updated Name",
        description="Updated description"
    )

    assert updated.name == "Updated Name"
    assert updated.description == "Updated description"


@pytest.mark.asyncio
async def test_archive_project(db_session: AsyncSession, test_project: Project, test_user: User):
    """Test archiving a project."""
    archived = await archive_project(db_session, test_project.id, test_user.id)

    assert archived.status == ProjectStatus.ARCHIVED.value


@pytest.mark.asyncio
async def test_delete_project_removes_prize_tags_without_nulling_project_id(
    db_session: AsyncSession,
    test_project: Project,
    test_user: User
):
    """Smoke test: deleting a project with tags must not violate NOT NULL constraints."""
    tag = await create_tag(
        db=db_session,
        project_id=test_project.id,
        name="Smoke Tag",
        color="#4F46E5",
        probability=100,
    )
    tag_id = tag.id

    await delete_project(db_session, test_project.id, test_user.id)

    deleted_project = await get_project_by_id(db_session, test_project.id)
    deleted_tag = await db_session.scalar(
        select(PrizeTag).where(PrizeTag.id == tag_id)
    )

    assert deleted_project is None
    assert deleted_tag is None


@pytest.mark.asyncio
async def test_verify_project_access_success(db_session: AsyncSession, test_project: Project, test_user: User):
    """Test verifying project access for owner."""
    project = await verify_project_access(db_session, test_user.id, test_project.id)

    assert project is not None
    assert project.id == test_project.id


@pytest.mark.asyncio
async def test_verify_project_access_not_owner(db_session: AsyncSession, test_project: Project, test_other_user: User):
    """Test verifying project access for non-owner."""
    from fastapi import HTTPException

    with pytest.raises(HTTPException) as exc_info:
        await verify_project_access(db_session, test_other_user.id, test_project.id)

    assert exc_info.value.status_code == 403


@pytest.mark.asyncio
async def test_verify_project_access_not_found(db_session: AsyncSession, test_user: User):
    """Test verifying project access for non-existent project."""
    from fastapi import HTTPException

    with pytest.raises(HTTPException) as exc_info:
        await verify_project_access(db_session, test_user.id, 9999)

    assert exc_info.value.status_code == 404


# ============== Project Router Tests ==============

@pytest.mark.asyncio
async def test_create_project_api(
    client: AsyncClient,
    test_user_token: str
):
    """Test creating a project via API."""
    response = await client.post(
        "/api/projects",
        json={
            "name": "API Project",
            "description": "Created via API",
            "is_public": True,
        },
        headers={"Authorization": f"Bearer {test_user_token}"},
    )

    assert response.status_code == 201
    data = response.json()
    assert data["name"] == "API Project"
    assert data["is_owner"] is True


@pytest.mark.asyncio
async def test_list_projects_api(client: AsyncClient, test_project: Project):
    """Test listing projects via API."""
    response = await client.get("/api/projects")

    assert response.status_code == 200
    data = response.json()
    assert data["total"] >= 1


@pytest.mark.asyncio
async def test_list_projects_public_only(client: AsyncClient, db_session: AsyncSession, test_user: User):
    """Test listing only public projects."""
    # Create a private project
    private_project = await create_project(
        db=db_session,
        name="Private Project",
        owner_user_id=test_user.id,
        description="Private",
        is_public=False,
        allow_search=False
    )

    response = await client.get("/api/projects")

    assert response.status_code == 200
    data = response.json()
    # Private project should not appear
    assert not any(p["id"] == private_project.id for p in data["items"])


@pytest.mark.asyncio
async def test_get_project_by_id_api(client: AsyncClient, test_project: Project, test_user_token: str):
    """Test getting a project by ID via API."""
    response = await client.get(
        f"/api/projects/{test_project.id}",
        headers={"Authorization": f"Bearer {test_user_token}"}
    )

    assert response.status_code == 200
    data = response.json()
    assert data["id"] == test_project.id
    assert data["name"] == test_project.name


@pytest.mark.asyncio
async def test_get_project_with_auth_shows_ownership(
    client: AsyncClient,
    test_user_token: str,
    test_project: Project
):
    """Test getting a project shows ownership status."""
    response = await client.get(
        f"/api/projects/{test_project.id}",
        headers={"Authorization": f"Bearer {test_user_token}"}
    )

    assert response.status_code == 200
    data = response.json()
    assert data["is_owner"] is True


@pytest.mark.asyncio
async def test_get_project_requires_auth(client: AsyncClient, test_project: Project):
    """Test that getting a project requires authentication."""
    response = await client.get(f"/api/projects/{test_project.id}")

    # HTTPBearer returns 403 when no token is provided
    assert response.status_code in [401, 403]


@pytest.mark.asyncio
async def test_get_nonexistent_project(client: AsyncClient, test_user_token: str):
    """Test getting a nonexistent project."""
    response = await client.get(
        "/api/projects/9999",
        headers={"Authorization": f"Bearer {test_user_token}"}
    )
    assert response.status_code == 404


@pytest.mark.asyncio
async def test_update_project_api(
    client: AsyncClient,
    test_user_token: str,
    test_project: Project
):
    """Test updating a project via API."""
    response = await client.patch(
        f"/api/projects/{test_project.id}",
        json={"name": "Updated via API"},
        headers={"Authorization": f"Bearer {test_user_token}"}
    )

    assert response.status_code == 200
    data = response.json()
    assert data["name"] == "Updated via API"


@pytest.mark.asyncio
async def test_update_project_unauthorized(
    client: AsyncClient,
    test_other_user_token: str,
    test_project: Project
):
    """Test that non-owner cannot update project."""
    response = await client.patch(
        f"/api/projects/{test_project.id}",
        json={"name": "Hacked Name"},
        headers={"Authorization": f"Bearer {test_other_user_token}"}
    )

    assert response.status_code == 403


@pytest.mark.asyncio
async def test_archive_project_api(
    client: AsyncClient,
    test_user_token: str,
    test_project: Project
):
    """Test archiving a project via API."""
    response = await client.post(
        f"/api/projects/{test_project.id}/archive",
        headers={"Authorization": f"Bearer {test_user_token}"}
    )

    assert response.status_code == 200


@pytest.mark.asyncio
async def test_archive_project_unauthorized(
    client: AsyncClient,
    test_other_user_token: str,
    test_project: Project
):
    """Test that non-owner cannot archive project."""
    response = await client.post(
        f"/api/projects/{test_project.id}/archive",
        headers={"Authorization": f"Bearer {test_other_user_token}"}
    )

    assert response.status_code == 403


@pytest.mark.asyncio
async def test_get_my_projects_api(
    client: AsyncClient,
    test_user_token: str,
    test_project: Project
):
    """Test getting user's own projects via API."""
    response = await client.get(
        "/api/projects/user/my-projects",
        headers={"Authorization": f"Bearer {test_user_token}"}
    )

    assert response.status_code == 200
    data = response.json()
    assert "projects" in data
    assert any(p["id"] == test_project.id for p in data["projects"])


# ============== Boundary and Edge Case Tests ==============

@pytest.mark.asyncio
async def test_create_project_empty_name(
    client: AsyncClient,
    test_user_token: str
):
    """Test creating a project with empty name."""
    response = await client.post(
        "/api/projects",
        json={
            "name": "",
            "description": "Empty name project",
        },
        headers={"Authorization": f"Bearer {test_user_token}"},
    )

    assert response.status_code == 422


@pytest.mark.asyncio
async def test_create_project_very_long_name(
    client: AsyncClient,
    test_user_token: str
):
    """Test creating a project with very long name."""
    long_name = "A" * 500
    response = await client.post(
        "/api/projects",
        json={
            "name": long_name,
            "description": "Long name project",
        },
        headers={"Authorization": f"Bearer {test_user_token}"},
    )

    # Should either succeed (truncated) or fail validation
    assert response.status_code in [201, 422]


@pytest.mark.asyncio
async def test_list_projects_with_pagination(client: AsyncClient, test_project: Project):
    """Test listing projects with pagination parameters."""
    response = await client.get("/api/projects?skip=0&limit=10")

    assert response.status_code == 200
    data = response.json()
    assert "items" in data
    assert "total" in data


@pytest.mark.asyncio
async def test_list_projects_with_search(client: AsyncClient, test_project: Project):
    """Test listing projects with search query."""
    response = await client.get(f"/api/projects?search={test_project.name[:4]}")

    assert response.status_code == 200
    data = response.json()
    assert data["total"] >= 1


@pytest.mark.asyncio
async def test_update_project_all_fields(
    client: AsyncClient,
    test_user_token: str,
    test_project: Project
):
    """Test updating all project fields."""
    response = await client.patch(
        f"/api/projects/{test_project.id}",
        json={
            "name": "Updated All Fields",
            "description": "Updated description",
            "is_public": False,
        },
        headers={"Authorization": f"Bearer {test_user_token}"}
    )

    assert response.status_code == 200
    data = response.json()
    assert data["name"] == "Updated All Fields"


@pytest.mark.asyncio
async def test_get_my_projects_no_auth(client: AsyncClient):
    """Test getting my projects without auth."""
    response = await client.get("/api/projects/user/my-projects")

    # HTTPBearer returns 403 when no token is provided
    assert response.status_code in [401, 403]


@pytest.mark.asyncio
async def test_archive_nonexistent_project(
    client: AsyncClient,
    test_user_token: str
):
    """Test archiving a non-existent project."""
    response = await client.post(
        "/api/projects/99999/archive",
        headers={"Authorization": f"Bearer {test_user_token}"}
    )

    assert response.status_code == 404


@pytest.mark.asyncio
async def test_update_nonexistent_project(
    client: AsyncClient,
    test_user_token: str
):
    """Test updating a non-existent project."""
    response = await client.patch(
        "/api/projects/99999",
        json={"name": "Doesn't exist"},
        headers={"Authorization": f"Bearer {test_user_token}"}
    )

    assert response.status_code == 404


@pytest.mark.asyncio
async def test_get_project_as_non_owner(
    client: AsyncClient,
    test_other_user_token: str,
    test_project: Project
):
    """Test getting a project as non-owner."""
    response = await client.get(
        f"/api/projects/{test_project.id}",
        headers={"Authorization": f"Bearer {test_other_user_token}"}
    )

    # Non-owner is forbidden from accessing project details (SECURITY FIX AUTHZ-VULN-01)
    assert response.status_code == 403


# ============== Additional Coverage Tests ==============

@pytest.mark.asyncio
async def test_create_project_with_password(
    client: AsyncClient,
    test_user_token: str
):
    """Test creating a project with password protection."""
    response = await client.post(
        "/api/projects",
        json={
            "name": "Password Protected",
            "description": "A password protected project",
            "is_public": True,
            "password": "secret123",
        },
        headers={"Authorization": f"Bearer {test_user_token}"},
    )

    assert response.status_code == 201
    data = response.json()
    assert data["has_password"] is False  # D12: 閲覧パスワードは保存しない


@pytest.mark.asyncio
async def test_create_project_private_allow_search(
    client: AsyncClient,
    test_user_token: str
):
    """Test creating a private project with search allowed."""
    response = await client.post(
        "/api/projects",
        json={
            "name": "Private Searchable",
            "description": "Private but searchable",
            "is_public": False,
            "allow_search": True,
        },
        headers={"Authorization": f"Bearer {test_user_token}"},
    )

    assert response.status_code == 201
    data = response.json()
    assert data["is_public"] is False
    assert data["allow_search"] is True


@pytest.mark.asyncio
async def test_list_projects_with_counts(
    client: AsyncClient,
    test_project: Project,
    test_target: Target,
    test_gacha_set: GachaSet
):
    """Test that listing projects includes target and gacha counts."""
    response = await client.get("/api/projects")

    assert response.status_code == 200
    data = response.json()

    # Find our project
    our_project = next((p for p in data["items"] if p["id"] == test_project.id), None)
    if our_project:
        assert "target_count" in our_project
        assert "gacha_set_count" in our_project


@pytest.mark.asyncio
async def test_get_my_projects_with_counts(
    client: AsyncClient,
    test_user_token: str,
    test_project: Project,
    test_target: Target,
    test_gacha_set: GachaSet
):
    """Test that my projects includes target and gacha counts."""
    response = await client.get(
        "/api/projects/user/my-projects",
        headers={"Authorization": f"Bearer {test_user_token}"}
    )

    assert response.status_code == 200
    data = response.json()
    assert "projects" in data

    # Find our project
    our_project = next((p for p in data["projects"] if p["id"] == test_project.id), None)
    if our_project:
        assert "target_count" in our_project
        assert "gacha_set_count" in our_project


@pytest.mark.asyncio
async def test_list_projects_pagination(
    client: AsyncClient,
    db_session: AsyncSession,
    test_user: User
):
    """Test project listing pagination."""
    # Create multiple projects
    for i in range(5):
        await create_project(
            db=db_session,
            name=f"Page Test Project {i}",
            owner_user_id=test_user.id,
            is_public=True,
            allow_search=True,  # 公開一覧は既定で出さない（2026-11-21）ので明示する
        )

    # Get first page
    response = await client.get("/api/projects?page=1&page_size=3")

    assert response.status_code == 200
    data = response.json()
    assert data["page"] == 1
    assert data["page_size"] == 3
    assert len(data["items"]) <= 3
    assert data["pages"] >= 1


@pytest.mark.asyncio
async def test_get_project_includes_counts(
    client: AsyncClient,
    test_user_token: str,
    test_project: Project,
    test_target: Target,
    test_gacha_set: GachaSet
):
    """Test that getting a project includes target and gacha counts."""
    response = await client.get(
        f"/api/projects/{test_project.id}",
        headers={"Authorization": f"Bearer {test_user_token}"}
    )

    assert response.status_code == 200
    data = response.json()
    assert "target_count" in data
    assert "gacha_set_count" in data
    assert data["is_owner"] is True


@pytest.mark.asyncio
async def test_update_project_with_password(
    client: AsyncClient,
    test_user_token: str,
    test_project: Project
):
    """Test updating project to add password."""
    response = await client.patch(
        f"/api/projects/{test_project.id}",
        json={"password": "newpassword"},
        headers={"Authorization": f"Bearer {test_user_token}"}
    )

    assert response.status_code == 200
    data = response.json()
    assert data["has_password"] is False  # D12: 閲覧パスワードは保存しない


@pytest.mark.asyncio
async def test_update_project_remove_password(
    client: AsyncClient,
    db_session: AsyncSession,
    test_user: User,
    test_user_token: str
):
    """Test updating project to change password."""
    # Create project with password
    project = await create_project(
        db=db_session,
        name="Password Project",
        owner_user_id=test_user.id,
        password="initialpass"
    )

    # Change password
    response = await client.patch(
        f"/api/projects/{project.id}",
        json={"password": "newpassword"},
        headers={"Authorization": f"Bearer {test_user_token}"}
    )

    assert response.status_code == 200
    data = response.json()
    # D12: 新しいパスワードは保存しないが、既存の値は消さない（本番のデータを変えない）
    assert data["has_password"] is True


@pytest.mark.asyncio
async def test_archive_project_response(
    client: AsyncClient,
    test_user_token: str,
    test_project: Project
):
    """Test archive project response format."""
    response = await client.post(
        f"/api/projects/{test_project.id}/archive",
        headers={"Authorization": f"Bearer {test_user_token}"}
    )

    assert response.status_code == 200
    data = response.json()
    assert "message" in data
    assert "status" in data
    assert "アーカイブ" in data["message"]


# ============== Security Tests ==============

@pytest.mark.asyncio
async def test_update_project_with_sql_injection(
    client: AsyncClient,
    test_user_token: str,
    test_project: Project
):
    """Test updating project with SQL injection attempt."""
    response = await client.patch(
        f"/api/projects/{test_project.id}",
        json={"name": "'; DROP TABLE projects; --"},
        headers={"Authorization": f"Bearer {test_user_token}"}
    )

    # Should either succeed with escaped name or fail validation
    assert response.status_code in [200, 422]


@pytest.mark.asyncio
async def test_create_project_with_xss(
    client: AsyncClient,
    test_user_token: str
):
    """Test creating project with XSS attempt."""
    response = await client.post(
        "/api/projects",
        json={
            "name": "<script>alert('xss')</script>",
            "description": "XSS test",
        },
        headers={"Authorization": f"Bearer {test_user_token}"},
    )

    # Should either succeed or fail validation
    assert response.status_code in [201, 422]


@pytest.mark.asyncio
async def test_list_projects_with_special_search(
    client: AsyncClient,
    test_project: Project
):
    """Test searching projects with special characters."""
    response = await client.get("/api/projects?search=%27%20OR%201%3D1")

    assert response.status_code == 200
    # Should not cause SQL injection
    data = response.json()
    assert "items" in data


@pytest.mark.asyncio
async def test_get_project_with_invalid_id_format(
    client: AsyncClient,
    test_user_token: str
):
    """Test getting project with invalid ID format."""
    response = await client.get(
        "/api/projects/invalid",
        headers={"Authorization": f"Bearer {test_user_token}"}
    )

    assert response.status_code in [400, 404, 422]

