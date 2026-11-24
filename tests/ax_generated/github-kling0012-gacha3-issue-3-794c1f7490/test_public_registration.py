"""Tests for POST /api/auth/register (invitation-free public registration)."""
import pytest
from sqlalchemy import select

from app.config import settings
from app.middleware import rate_limit
from app.middleware.rate_limit import _fallback_store
from app.models.user import User
from app.utils.security import hash_password


REGISTER_URL = "/api/auth/register"
INVITE_REGISTER_URL = "/api/auth/invite/register"
LOGIN_URL = "/api/auth/login"
ME_URL = "/api/auth/me"

PASSWORD = "example-password"
SHORT_PASSWORD = "example"
LONG_PASSWORD = "example-" + ("a" * 93)
DUPLICATE_EMAIL_MESSAGE = "このメールアドレスは既に使用されています"
SHORT_PASSWORD_MESSAGE = "パスワードは8文字以上で入力してください"
LONG_PASSWORD_MESSAGE = "パスワードは100文字以下で入力してください"


@pytest.fixture(autouse=True)
def isolate_rate_limiting(monkeypatch: pytest.MonkeyPatch):
    """Use the in-memory rate limiter only; never contact Redis."""
    _fallback_store.clear()

    async def no_redis():
        return None

    monkeypatch.setattr(rate_limit, "_get_redis", no_redis)
    yield
    _fallback_store.clear()


@pytest.fixture
def open_registration(monkeypatch: pytest.MonkeyPatch):
    """Enable the documented OPEN_REGISTRATION gate for the success paths."""
    monkeypatch.setattr(settings, "OPEN_REGISTRATION", True)


@pytest.fixture
def closed_registration(monkeypatch: pytest.MonkeyPatch):
    """Disable the documented OPEN_REGISTRATION gate."""
    monkeypatch.setattr(settings, "OPEN_REGISTRATION", False)


def _set_cookie_names(response) -> set[str]:
    return {
        header.split("=", 1)[0].strip()
        for header in response.headers.get_list("set-cookie")
    }


@pytest.mark.asyncio
async def test_register_without_invitation_returns_created_user_from_me(
    client, open_registration
):
    email = "example-register@example.com"

    response = await client.post(
        REGISTER_URL,
        json={"email": email, "password": PASSWORD, "agree_terms": True},
    )

    assert response.status_code == 201

    me_response = await client.get(ME_URL)
    assert me_response.status_code == 200
    user = me_response.json()["user"]
    assert user["email"] == email
    assert user["site_role"] == "normal"


@pytest.mark.asyncio
async def test_register_with_site_role_in_body_creates_normal_user(
    client, db_session, open_registration
):
    email = "example-role-injection@example.com"

    response = await client.post(
        REGISTER_URL,
        json={
            "email": email,
            "password": PASSWORD, "agree_terms": True,
            "site_role": "super_admin",
        },
    )

    assert response.status_code == 201
    assert response.json()["user"]["site_role"] == "normal"

    result = await db_session.execute(select(User).where(User.email == email))
    created_user = result.scalar_one()
    assert created_user.site_role == "normal"


@pytest.mark.asyncio
async def test_register_duplicate_email_returns_400_with_invite_message(
    client, test_user: User, open_registration
):
    response = await client.post(
        REGISTER_URL,
        json={"email": test_user.email, "password": PASSWORD, "agree_terms": True},
    )

    assert response.status_code == 400
    assert response.json()["detail"] == DUPLICATE_EMAIL_MESSAGE


@pytest.mark.asyncio
async def test_register_password_shorter_than_8_returns_400_with_invite_message(
    client, open_registration
):
    response = await client.post(
        REGISTER_URL,
        json={"email": "example-short@example.com", "password": SHORT_PASSWORD, "agree_terms": True},
    )

    assert response.status_code == 400
    assert response.json()["detail"] == SHORT_PASSWORD_MESSAGE


@pytest.mark.asyncio
async def test_register_password_longer_than_100_returns_400_with_invite_message(
    client, open_registration
):
    response = await client.post(
        REGISTER_URL,
        json={"email": "example-long@example.com", "password": LONG_PASSWORD, "agree_terms": True},
    )

    assert response.status_code == 400
    assert response.json()["detail"] == LONG_PASSWORD_MESSAGE


@pytest.mark.asyncio
async def test_register_sets_access_and_refresh_cookies(client, open_registration):
    response = await client.post(
        REGISTER_URL,
        json={"email": "example-cookies@example.com", "password": PASSWORD, "agree_terms": True},
    )

    assert response.status_code == 201
    cookie_names = _set_cookie_names(response)
    assert "access_token" in cookie_names
    assert "refresh_token" in cookie_names


@pytest.mark.asyncio
async def test_register_sets_same_cookie_names_as_invite_registration(
    client, invite_token, open_registration
):
    register_response = await client.post(
        REGISTER_URL,
        json={"email": "example-parity@example.com", "password": PASSWORD, "agree_terms": True},
    )
    invite_response = await client.post(
        INVITE_REGISTER_URL,
        json={"token": invite_token, "password": PASSWORD, "agree_terms": True},
    )

    assert register_response.status_code == 201
    assert invite_response.status_code == 201
    assert _set_cookie_names(register_response) == _set_cookie_names(invite_response)


@pytest.mark.asyncio
async def test_invite_registration_still_sets_refresh_cookie(client, invite_token):
    response = await client.post(
        INVITE_REGISTER_URL,
        json={"token": invite_token, "password": PASSWORD, "agree_terms": True},
    )

    assert response.status_code == 201
    assert "refresh_token" in _set_cookie_names(response)


@pytest.mark.asyncio
async def test_invite_registration_still_creates_user_with_invited_role(
    client, invite_token
):
    response = await client.post(
        INVITE_REGISTER_URL,
        json={"token": invite_token, "password": PASSWORD, "agree_terms": True, "username": "invited"},
    )

    assert response.status_code == 201
    user = response.json()["user"]
    assert user["email"] == "newuser@example.com"
    assert user["site_role"] == "normal"


@pytest.mark.asyncio
async def test_register_applies_default_storage_quota(
    client, db_session, open_registration
):
    email = "example-quota@example.com"

    response = await client.post(
        REGISTER_URL,
        json={"email": email, "password": PASSWORD, "agree_terms": True},
    )

    assert response.status_code == 201
    result = await db_session.execute(select(User).where(User.email == email))
    created_user = result.scalar_one()
    assert created_user.storage_quota_bytes == settings.DEFAULT_STORAGE_QUOTA_BYTES


@pytest.mark.asyncio
async def test_register_closed_gate_returns_403_without_creating_user(
    client, db_session, closed_registration
):
    email = "example-closed@example.com"

    response = await client.post(
        REGISTER_URL,
        json={"email": email, "password": PASSWORD, "agree_terms": True},
    )

    assert response.status_code == 403
    result = await db_session.execute(select(User).where(User.email == email))
    assert result.scalar_one_or_none() is None


@pytest.mark.asyncio
async def test_login_still_sets_access_and_refresh_cookies(client, db_session):
    user = User(
        email="example-login@example.com",
        password_hash=hash_password(PASSWORD),
        username="login-user",
        is_active=True,
    )
    db_session.add(user)
    await db_session.commit()

    response = await client.post(
        LOGIN_URL,
        json={"email": user.email, "password": PASSWORD, "agree_terms": True},
    )

    assert response.status_code == 200
    cookie_names = _set_cookie_names(response)
    assert "access_token" in cookie_names
    assert "refresh_token" in cookie_names
    assert "auth_hint" in cookie_names
