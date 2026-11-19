import pytest
from sqlalchemy import func, select

from app.config import settings
from app.middleware.rate_limit import _fallback_store
from app.models.user import User
from app.utils.security import hash_password


@pytest.fixture(autouse=True)
def clear_rate_limit_fallback_store():
    _fallback_store.clear()
    yield
    _fallback_store.clear()


async def _count_users(db_session, email):
    result = await db_session.execute(select(func.count(User.id)).where(User.email == email))
    return result.scalar_one()


@pytest.mark.asyncio
async def test_public_register_without_invitation_creates_and_retrieves_user(client):
    response = await client.post(
        "/api/auth/register",
        json={
            "email": "public-register@example.com",
            "password": "example-password",
        },
    )

    assert response.status_code == 201
    body = response.json()
    assert body["token_type"] == "bearer"
    assert body["access_token"]
    assert body["user"]["email"] == "public-register@example.com"
    assert body["user"]["username"] is None
    assert "access_token" in response.cookies
    assert "auth_hint" in response.cookies

    me_response = await client.get("/api/auth/me")

    assert me_response.status_code == 200
    assert me_response.json()["email"] == "public-register@example.com"


@pytest.mark.asyncio
async def test_public_register_with_role_input_creates_normal_user(client, db_session):
    response = await client.post(
        "/api/auth/register",
        json={
            "email": "forced-normal@example.com",
            "password": "example-password",
            "username": "forced-normal",
            "site_role": "super_admin",
        },
    )

    assert response.status_code == 201
    result = await db_session.execute(select(User).where(User.email == "forced-normal@example.com"))
    user = result.scalar_one()
    assert user.site_role == "normal"


@pytest.mark.asyncio
async def test_public_register_uses_default_storage_quota(client, db_session):
    response = await client.post(
        "/api/auth/register",
        json={
            "email": "default-quota@example.com",
            "password": "example-password",
        },
    )

    assert response.status_code == 201
    result = await db_session.execute(select(User).where(User.email == "default-quota@example.com"))
    user = result.scalar_one()
    assert user.storage_quota_bytes == settings.DEFAULT_STORAGE_QUOTA_BYTES


@pytest.mark.asyncio
async def test_public_register_duplicate_email_rejects_second_user(client, db_session, test_user):
    response = await client.post(
        "/api/auth/register",
        json={
            "email": test_user.email,
            "password": "example-password",
        },
    )

    assert response.status_code == 400
    assert await _count_users(db_session, test_user.email) == 1


@pytest.mark.asyncio
async def test_public_register_empty_password_rejects_user(client, db_session):
    response = await client.post(
        "/api/auth/register",
        json={
            "email": "short-password@example.com",
            "password": "",
        },
    )

    assert response.status_code == 400
    assert await _count_users(db_session, "short-password@example.com") == 0


@pytest.mark.asyncio
async def test_public_register_too_long_password_rejects_user(client, db_session):
    response = await client.post(
        "/api/auth/register",
        json={
            "email": "long-password@example.com",
            "password": "example-" + "x" * 93,
        },
    )

    assert response.status_code == 400
    assert await _count_users(db_session, "long-password@example.com") == 0


@pytest.mark.asyncio
async def test_public_register_supplied_username_is_stored(client, db_session):
    response = await client.post(
        "/api/auth/register",
        json={
            "email": "named-user@example.com",
            "password": "example-password",
            "username": "named-user",
        },
    )

    assert response.status_code == 201
    result = await db_session.execute(select(User).where(User.email == "named-user@example.com"))
    user = result.scalar_one()
    assert user.username == "named-user"


@pytest.mark.asyncio
async def test_invite_registration_success_behavior_is_unchanged(client, invite_token):
    response = await client.post(
        "/api/auth/invite/register",
        json={
            "token": invite_token,
            "password": "example-password",
        },
    )

    assert response.status_code == 201
    assert response.json()["user"]["email"] == "newuser@example.com"


@pytest.mark.asyncio
async def test_login_success_behavior_is_unchanged(client, db_session):
    user = User(
        email="login@example.com",
        password_hash=hash_password("example-password"),
        username="login-user",
        is_active=True,
    )
    db_session.add(user)
    await db_session.commit()

    response = await client.post(
        "/api/auth/login",
        json={
            "email": "login@example.com",
            "password": "example-password",
        },
    )

    assert response.status_code == 200
    assert response.json()["user"]["email"] == "login@example.com"
