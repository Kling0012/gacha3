"""公開登録 API の境界と招待・ログインとの互換性を確かめるテスト。"""

from datetime import datetime, timedelta, timezone

from sqlalchemy import select

from app.config import settings
from app.routers import auth as auth_router
from app.models.invitation import InvitationToken
from app.models.user import User
from app.utils.security import hash_password


async def _register(client, email: str, password: str, **extra):
    return await client.post(
        "/api/auth/register",
        json={"email": email, "password": password, **extra},
    )


async def _open_registration(monkeypatch):
    monkeypatch.setitem(settings.__dict__, "OPEN_REGISTRATION", True)


def _disable_register_rate_limit(monkeypatch):
    async def no_rate_limit(*args, **kwargs):
        return None

    monkeypatch.setattr(auth_router, "check_rate_limit", no_rate_limit)


async def test_public_register_authenticates_new_normal_user(client):
    response = await _register(
        client,
        "public-new@example.com",
        "example-password123",
    )

    assert response.status_code == 201, response.text
    current_user_response = await client.get("/api/auth/me")
    assert current_user_response.status_code == 200
    current_user = current_user_response.json()["user"]
    assert current_user["email"] == "public-new@example.com"
    assert current_user["site_role"] == "normal"


async def test_public_register_ignores_site_role_in_body(client, db_session, monkeypatch):
    await _open_registration(monkeypatch)

    response = await _register(
        client,
        "public-role@example.com",
        "example-password123",
        site_role="super_admin",
    )

    assert response.status_code == 201, response.text
    result = await db_session.execute(
        select(User).where(User.email == "public-role@example.com")
    )
    user = result.scalar_one()
    assert user.site_role == "normal"


async def test_public_register_uses_default_storage_quota(client, db_session, monkeypatch):
    await _open_registration(monkeypatch)

    response = await _register(
        client,
        "public-quota@example.com",
        "example-password123",
    )

    assert response.status_code == 201, response.text
    result = await db_session.execute(
        select(User).where(User.email == "public-quota@example.com")
    )
    user = result.scalar_one()
    assert user.storage_quota_bytes == settings.DEFAULT_STORAGE_QUOTA_BYTES


async def test_public_register_stores_optional_username(client, monkeypatch):
    await _open_registration(monkeypatch)

    response = await _register(
        client,
        "public-username@example.com",
        "example-password123",
        username="public-user",
    )

    assert response.status_code == 201, response.text
    assert response.json()["user"]["username"] == "public-user"


async def test_public_register_minimum_password_boundary(client, monkeypatch):
    await _open_registration(monkeypatch)

    rejected = await _register(
        client,
        "public-short@example.com",
        "example",
    )
    accepted = await _register(
        client,
        "public-eight@example.com",
        "example-password123",
    )

    assert rejected.status_code == 400
    assert rejected.json()["detail"] == "パスワードは8文字以上で入力してください"
    assert accepted.status_code == 201


async def test_public_register_maximum_password_boundary(client, monkeypatch):
    await _open_registration(monkeypatch)

    accepted = await _register(
        client,
        "public-100@example.com",
        "example-" + "x" * 92,
    )
    rejected = await _register(
        client,
        "public-101@example.com",
        "example-" + "x" * 93,
    )

    assert accepted.status_code == 201
    assert rejected.status_code == 400
    assert rejected.json()["detail"] == "パスワードは100文字以下で入力してください"


async def test_public_register_rejects_existing_email_with_invite_message(
    client,
    test_user,
    monkeypatch,
):
    await _open_registration(monkeypatch)
    response = await _register(client, test_user.email, "example-password123")

    assert response.status_code == 400
    assert response.json()["detail"] == "このメールアドレスは既に使用されています"


async def _create_normal_invitation(db_session, creator: User, token: str) -> None:
    db_session.add(
        InvitationToken(
            token=token,
            site_role="normal",
            created_by=creator.id,
            expires_at=datetime.now(timezone.utc) + timedelta(days=1),
            invite_email=None,
        )
    )
    await db_session.commit()


async def test_public_register_response_matches_invite_auth_response(
    client,
    db_session,
    test_user,
    monkeypatch,
):
    await _open_registration(monkeypatch)
    _disable_register_rate_limit(monkeypatch)
    await _create_normal_invitation(db_session, test_user, "example-invite-token")

    invite_response = await client.post(
        "/api/auth/invite/register",
        json={
            "token": "example-invite-token",
            "email": "invite-response@example.com",
            "password": "example-password123",
        },
    )
    public_response = await _register(
        client,
        "public-response@example.com",
        "example-password123",
    )

    assert invite_response.status_code == 201
    assert public_response.status_code == 201
    assert set(public_response.json()) == set(invite_response.json())
    assert set(public_response.json()["user"]) == set(invite_response.json()["user"])


def _cookie_names(response):
    return {
        header.split("=", 1)[0]
        for header in response.headers.get_list("set-cookie")
    }


async def test_public_register_sets_same_cookies_as_invite_register(
    client,
    db_session,
    test_user,
    monkeypatch,
):
    await _open_registration(monkeypatch)
    _disable_register_rate_limit(monkeypatch)
    await _create_normal_invitation(db_session, test_user, "example-cookie-token")

    invite_response = await client.post(
        "/api/auth/invite/register",
        json={
            "token": "example-cookie-token",
            "email": "invite-cookie@example.com",
            "password": "example-password123",
        },
    )
    public_response = await _register(
        client,
        "public-cookie@example.com",
        "example-password123",
    )

    assert invite_response.status_code == 201
    assert public_response.status_code == 201
    assert _cookie_names(public_response) == _cookie_names(invite_response)


async def test_existing_invite_validate_and_register_flow_is_unchanged(
    client,
    db_session,
    test_user,
    monkeypatch,
):
    _disable_register_rate_limit(monkeypatch)
    await _create_normal_invitation(db_session, test_user, "example-existing-token")

    validated = await client.get(
        "/api/auth/invite/validate",
        params={"token": "example-existing-token"},
    )
    registered = await client.post(
        "/api/auth/invite/register",
        json={
            "token": "example-existing-token",
            "email": "existing-invite@example.com",
            "password": "example-password123",
        },
    )

    assert validated.status_code == 200
    assert registered.status_code == 201


async def test_existing_login_flow_is_unchanged(client, db_session):
    user = User(
        email="login-existing@example.com",
        password_hash=hash_password("example-password123"),
        username="login-existing",
        is_active=True,
    )
    db_session.add(user)
    await db_session.commit()

    response = await client.post(
        "/api/auth/login",
        json={
            "email": "login-existing@example.com",
            "password": "example-password123",
        },
    )

    assert response.status_code == 200
    assert response.json()["user"]["email"] == "login-existing@example.com"
