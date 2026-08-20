"""
Site user management API tests — cookie-auth (super_admin) contract.

The admin router is mounted on the main app at /api/auth/admin with a
get_current_super_admin dependency, so every endpoint must reject
unauthenticated and non-super_admin callers while letting super_admins
manage users (list / create / role / active / storage / password / delete).
"""
import pytest
from httpx import AsyncClient

from app.models.user import User
from app.utils.security import create_access_token


def _admin_headers(token: str) -> dict:
    return {"Authorization": f"Bearer {token}"}


@pytest.mark.asyncio
async def test_user_management_requires_authentication(client: AsyncClient):
    """未認証リクエストは401（cookie認証の依存が効いている）"""
    resp = await client.get("/api/auth/admin/users")
    assert resp.status_code == 401


@pytest.mark.asyncio
async def test_user_management_rejects_normal_user(client: AsyncClient, test_user: User):
    """super_admin 以外のログインユーザーは403"""
    token = create_access_token({"sub": test_user.id})
    resp = await client.get(
        "/api/auth/admin/users",
        headers=_admin_headers(token),
    )
    assert resp.status_code == 403


@pytest.mark.asyncio
async def test_super_admin_lists_all_users(
    client: AsyncClient, super_admin_token: str, test_user: User, super_admin_user: User
):
    """super_admin は全ユーザー（自分以外を含む）を一覧できる"""
    resp = await client.get(
        "/api/auth/admin/users",
        headers=_admin_headers(super_admin_token),
    )
    assert resp.status_code == 200, resp.text
    emails = [u["email"] for u in resp.json()]
    assert test_user.email in emails
    assert super_admin_user.email in emails


@pytest.mark.asyncio
async def test_super_admin_creates_user_with_site_role(
    client: AsyncClient, super_admin_token: str
):
    """ユーザー作成: site_role クエリで normal/super_admin を指定できる"""
    resp = await client.post(
        "/api/auth/admin/users",
        json={
            "email": "managed-admin@example.com",
            "password": "password123",
            "username": "managed-admin",
        },
        params={"site_role": "super_admin"},
        headers=_admin_headers(super_admin_token),
    )
    assert resp.status_code == 201, resp.text
    body = resp.json()
    assert body["email"] == "managed-admin@example.com"
    assert body["site_role"] == "super_admin"

    invalid = await client.post(
        "/api/auth/admin/users",
        json={"email": "x@example.com", "password": "password123"},
        params={"site_role": "owner"},
        headers=_admin_headers(super_admin_token),
    )
    assert invalid.status_code == 400


@pytest.mark.asyncio
async def test_super_admin_updates_role_and_active(
    client: AsyncClient, super_admin_token: str, test_user: User, db_session
):
    """権限変更と有効/無効化がDBへ反映される"""
    role = await client.patch(
        f"/api/auth/admin/users/{test_user.id}/role",
        params={"site_role": "super_admin"},
        headers=_admin_headers(super_admin_token),
    )
    assert role.status_code == 200, role.text
    assert role.json()["user"]["site_role"] == "super_admin"

    await db_session.refresh(test_user)
    assert test_user.site_role == "super_admin"

    deactivate = await client.patch(
        f"/api/auth/admin/users/{test_user.id}/active",
        params={"is_active": False},
        headers=_admin_headers(super_admin_token),
    )
    assert deactivate.status_code == 200, deactivate.text

    await db_session.refresh(test_user)
    assert test_user.is_active is False


@pytest.mark.asyncio
async def test_super_admin_updates_storage_settings(
    client: AsyncClient, super_admin_token: str, test_user: User, db_session
):
    """ストレージquotaとファイル有効期限を設定できる（不正値は400）"""
    resp = await client.patch(
        f"/api/auth/admin/users/{test_user.id}/storage",
        json={"storage_quota_bytes": 5000, "file_expiry_days": 14},
        headers=_admin_headers(super_admin_token),
    )
    assert resp.status_code == 200, resp.text

    await db_session.refresh(test_user)
    assert test_user.storage_quota_bytes == 5000
    assert test_user.file_expiry_days == 14

    invalid = await client.patch(
        f"/api/auth/admin/users/{test_user.id}/storage",
        json={"file_expiry_days": 0},
        headers=_admin_headers(super_admin_token),
    )
    assert invalid.status_code == 400

    reset = await client.patch(
        f"/api/auth/admin/users/{test_user.id}/storage",
        json={"reset_quota": True, "reset_expiry": True},
        headers=_admin_headers(super_admin_token),
    )
    assert reset.status_code == 200, reset.text

    await db_session.refresh(test_user)
    assert test_user.storage_quota_bytes is None
    assert test_user.file_expiry_days is None


@pytest.mark.asyncio
async def test_super_admin_changes_password(
    client: AsyncClient, super_admin_token: str, test_user: User
):
    """パスワード変更: 8文字未満は400"""
    too_short = await client.patch(
        f"/api/auth/admin/users/{test_user.id}/password",
        json={"new_password": "short"},
        headers=_admin_headers(super_admin_token),
    )
    assert too_short.status_code == 400

    resp = await client.patch(
        f"/api/auth/admin/users/{test_user.id}/password",
        json={"new_password": "new-password-123"},
        headers=_admin_headers(super_admin_token),
    )
    assert resp.status_code == 200, resp.text


@pytest.mark.asyncio
async def test_super_admin_deletes_user(
    client: AsyncClient, super_admin_token: str, test_user: User
):
    """ユーザー削除: 削除後の一覧に含まれなくなる"""
    resp = await client.delete(
        f"/api/auth/admin/users/{test_user.id}",
        headers=_admin_headers(super_admin_token),
    )
    assert resp.status_code == 200, resp.text

    listing = await client.get(
        "/api/auth/admin/users",
        headers=_admin_headers(super_admin_token),
    )
    assert listing.status_code == 200
    emails = [u["email"] for u in listing.json()]
    assert test_user.email not in emails


@pytest.mark.asyncio
async def test_unknown_user_returns_404(client: AsyncClient, super_admin_token: str):
    """存在しないユーザーへの操作は404"""
    resp = await client.delete(
        "/api/auth/admin/users/99999",
        headers=_admin_headers(super_admin_token),
    )
    assert resp.status_code == 404
