import pytest

from app.config import settings
from app.models.user import User
from app.utils.security import hash_password


@pytest.fixture(autouse=True)
def allow_registration_rate_limit(monkeypatch):
    async def allow(*args, **kwargs):
        return None

    monkeypatch.setattr("app.routers.auth.check_rate_limit", allow)


def _cookie_attributes(response):
    cookies = {}
    for header in response.headers.get_list("set-cookie"):
        name, value = header.split("=", 1)
        cookies[name] = f"{name}=<value>{value.split(';', 1)[1]}"
    return cookies


class TestPublicRegistration:
    @pytest.mark.asyncio
    async def test_public_register_without_invitation_returns_current_normal_user(
        self, client
    ):
        response = await client.post(
            "/api/auth/register",
            json={
                "email": "public-register@example.com",
                "password": "example-password123",
                "username": "public-register",
            },
        )

        assert response.status_code == 201
        me_response = await client.get("/api/auth/me")
        assert me_response.status_code == 200
        assert me_response.json()["email"] == "public-register@example.com"
        assert me_response.json()["username"] == "public-register"
        assert me_response.json()["site_role"] == "normal"

    @pytest.mark.asyncio
    async def test_public_register_without_username_creates_user_without_username(
        self, client
    ):
        response = await client.post(
            "/api/auth/register",
            json={
                "email": "no-username@example.com",
                "password": "example-password123",
            },
        )

        assert response.status_code == 201
        assert response.json()["user"]["username"] is None

    @pytest.mark.asyncio
    async def test_public_register_returns_invite_auth_response_shape(
        self, client, invite_token
    ):
        invite_response = await client.post(
            "/api/auth/invite/register",
            json={"token": invite_token, "password": "example-password123"},
        )
        public_response = await client.post(
            "/api/auth/register",
            json={
                "email": "response-shape@example.com",
                "password": "example-password123",
            },
        )

        assert invite_response.status_code == 201
        assert public_response.status_code == 201
        assert set(public_response.json()) == set(invite_response.json())
        assert set(public_response.json()["user"]) == set(
            invite_response.json()["user"]
        )
        assert public_response.json()["token_type"] == "bearer"
        assert public_response.json()["access_token"]

    @pytest.mark.asyncio
    async def test_public_register_sets_same_auth_cookie_attributes_as_invite(
        self, client, invite_token
    ):
        invite_response = await client.post(
            "/api/auth/invite/register",
            json={"token": invite_token, "password": "example-password123"},
        )
        public_response = await client.post(
            "/api/auth/register",
            json={
                "email": "cookie-parity@example.com",
                "password": "example-password123",
            },
        )

        assert invite_response.status_code == 201
        assert public_response.status_code == 201
        assert _cookie_attributes(public_response) == _cookie_attributes(
            invite_response
        )

    @pytest.mark.asyncio
    async def test_public_register_with_existing_email_returns_400(
        self, client, test_user
    ):
        response = await client.post(
            "/api/auth/register",
            json={
                "email": test_user.email,
                "password": "example-password123",
            },
        )

        assert response.status_code == 400
        assert response.json()["detail"] == "このメールアドレスは既に使用されています"

    @pytest.mark.asyncio
    async def test_public_register_with_seven_character_password_returns_400(
        self, client
    ):
        response = await client.post(
            "/api/auth/register",
            json={
                "email": "short-password@example.com",
                "password": "example",
            },
        )

        assert response.status_code == 400
        assert response.json()["detail"] == "パスワードは8文字以上で入力してください"

    @pytest.mark.asyncio
    async def test_public_register_with_101_character_password_returns_400(
        self, client
    ):
        response = await client.post(
            "/api/auth/register",
            json={
                "email": "long-password@example.com",
                "password": "example-" + "a" * 93,
            },
        )

        assert response.status_code == 400
        assert response.json()["detail"] == "パスワードは100文字以下で入力してください"

    @pytest.mark.asyncio
    async def test_public_register_ignores_requested_site_role(self, client):
        response = await client.post(
            "/api/auth/register",
            json={
                "email": "role-ignored@example.com",
                "password": "example-password123",
                "site_role": "super_admin",
            },
        )

        assert response.status_code == 201
        me_response = await client.get("/api/auth/me")
        assert me_response.status_code == 200
        assert me_response.json()["site_role"] == "normal"

    @pytest.mark.asyncio
    async def test_public_register_assigns_default_storage_quota(self, client):
        response = await client.post(
            "/api/auth/register",
            json={
                "email": "default-quota@example.com",
                "password": "example-password123",
            },
        )

        assert response.status_code == 201
        assert response.json()["user"]["storage_quota_bytes"] == (
            settings.DEFAULT_STORAGE_QUOTA_BYTES
        )

    @pytest.mark.asyncio
    async def test_invite_register_without_valid_token_still_returns_400(
        self, client
    ):
        response = await client.post(
            "/api/auth/invite/register",
            json={"token": "example-token", "password": "example-password123"},
        )

        assert response.status_code == 400
        assert response.json()["detail"] == "無効な招待トークンです"

    @pytest.mark.asyncio
    async def test_login_with_existing_credentials_still_returns_auth_response(
        self, client, db_session
    ):
        user = User(
            email="login-unchanged@example.com",
            password_hash=hash_password("example-password123"),
            is_active=True,
            site_role="normal",
        )
        db_session.add(user)
        await db_session.commit()
        await db_session.refresh(user)

        response = await client.post(
            "/api/auth/login",
            json={
                "email": user.email,
                "password": "example-password123",
            },
        )

        assert response.status_code == 200
        assert response.json()["token_type"] == "bearer"
        assert response.json()["user"]["email"] == user.email
