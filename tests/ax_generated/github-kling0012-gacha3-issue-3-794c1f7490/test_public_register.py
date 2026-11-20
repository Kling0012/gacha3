"""公開登録 API のテスト。"""

from datetime import datetime, timedelta, timezone
from http.cookies import SimpleCookie

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import settings
from app.models.invitation import InvitationToken
from app.models.user import User
from app.routers import auth as auth_router
from app.utils.security import hash_password


PUBLIC_REGISTER_URL = "/api/auth/register"
INVITE_REGISTER_URL = "/api/auth/invite/register"
PUBLIC_PASSWORD = "example-password"


def _public_payload(**overrides):
    payload = {
        "email": "public-register@example.com",
        "password": PUBLIC_PASSWORD,
    }
    payload.update(overrides)
    return payload


async def _create_invitation(db_session: AsyncSession, test_user: User) -> str:
    invitation = InvitationToken(
        token="example-invite-token",
        site_role="normal",
        created_by=test_user.id,
        expires_at=datetime.now(timezone.utc) + timedelta(days=1),
    )
    db_session.add(invitation)
    await db_session.commit()
    return invitation.token


def _cookie_parameters(response) -> dict[str, dict[str, str]]:
    cookies: dict[str, dict[str, str]] = {}
    for header in response.headers.get_list("set-cookie"):
        cookie = SimpleCookie()
        cookie.load(header)
        for name, morsel in cookie.items():
            cookies[name] = dict(morsel)
    return cookies


async def test_public_register_creates_normal_user_and_authenticates_me(
    client,
    monkeypatch,
):
    monkeypatch.setitem(settings.__dict__, "OPEN_REGISTRATION", True)

    response = await client.post(PUBLIC_REGISTER_URL, json=_public_payload())

    assert response.status_code == 201
    me_response = await client.get("/api/auth/me")
    assert me_response.status_code == 200
    assert me_response.json()["user"]["email"] == "public-register@example.com"
    assert me_response.json()["user"]["site_role"] == "normal"


async def test_public_register_ignores_site_role_in_request_body(
    client,
    db_session: AsyncSession,
    monkeypatch,
):
    monkeypatch.setitem(settings.__dict__, "OPEN_REGISTRATION", True)

    response = await client.post(
        PUBLIC_REGISTER_URL,
        json=_public_payload(site_role="super_admin"),
    )

    assert response.status_code == 201
    assert response.json()["user"]["site_role"] == "normal"
    result = await db_session.execute(
        select(User).where(User.email == "public-register@example.com")
    )
    assert result.scalar_one().site_role == "normal"


async def test_public_register_assigns_default_storage_quota(
    client,
    db_session: AsyncSession,
    monkeypatch,
):
    monkeypatch.setitem(settings.__dict__, "OPEN_REGISTRATION", True)

    response = await client.post(PUBLIC_REGISTER_URL, json=_public_payload())

    assert response.status_code == 201
    result = await db_session.execute(
        select(User).where(User.email == "public-register@example.com")
    )
    created_user = result.scalar_one()
    assert created_user.storage_quota_bytes == settings.DEFAULT_STORAGE_QUOTA_BYTES


async def test_public_register_duplicate_email_returns_exact_conflict_message(
    client,
    test_user: User,
    monkeypatch,
):
    monkeypatch.setitem(settings.__dict__, "OPEN_REGISTRATION", True)

    response = await client.post(
        PUBLIC_REGISTER_URL,
        json=_public_payload(email="test@example.com"),
    )

    assert response.status_code == 400
    assert response.json()["detail"] == "このメールアドレスは既に使用されています"


async def test_public_register_short_password_returns_invite_password_error(
    client,
    monkeypatch,
):
    monkeypatch.setitem(settings.__dict__, "OPEN_REGISTRATION", True)

    response = await client.post(
        PUBLIC_REGISTER_URL,
        json=_public_payload(password="example"),
    )

    assert response.status_code == 400
    assert response.json()["detail"] == "パスワードは8文字以上で入力してください"


async def test_public_register_long_password_returns_invite_password_error(
    client,
    monkeypatch,
):
    monkeypatch.setitem(settings.__dict__, "OPEN_REGISTRATION", True)

    response = await client.post(
        PUBLIC_REGISTER_URL,
        json=_public_payload(password="example-password" + "x" * 85),
    )

    assert response.status_code == 400
    assert response.json()["detail"] == "パスワードは100文字以下で入力してください"


async def test_public_register_response_and_cookie_contract_match_invite_registration(
    client,
    db_session: AsyncSession,
    test_user: User,
    monkeypatch,
):
    monkeypatch.setitem(settings.__dict__, "OPEN_REGISTRATION", True)

    async def allowed_rate_limit(request, limit, prefix):
        return None

    monkeypatch.setattr(auth_router, "check_rate_limit", allowed_rate_limit, raising=False)
    invitation_token = await _create_invitation(db_session, test_user)

    public_response = await client.post(PUBLIC_REGISTER_URL, json=_public_payload())
    invite_response = await client.post(
        INVITE_REGISTER_URL,
        json={
            "token": invitation_token,
            "email": "invited-register@example.com",
            "password": PUBLIC_PASSWORD,
        },
    )

    assert public_response.status_code == 201
    assert invite_response.status_code == 201
    assert set(public_response.json()) == set(invite_response.json())
    assert set(public_response.json()["user"]) == set(invite_response.json()["user"])
    assert public_response.json()["token_type"] == invite_response.json()["token_type"]

    public_cookies = _cookie_parameters(public_response)
    invite_cookies = _cookie_parameters(invite_response)
    assert set(public_cookies) == set(invite_cookies)
    for cookie_name in invite_cookies:
        assert public_cookies[cookie_name] == invite_cookies[cookie_name]


async def test_public_register_is_rejected_when_registration_is_closed(client, monkeypatch):
    monkeypatch.setitem(settings.__dict__, "OPEN_REGISTRATION", False)

    response = await client.post(PUBLIC_REGISTER_URL, json=_public_payload())

    assert response.status_code == 403
    assert response.json()["detail"] == "新規登録は受け付けていません"


async def test_open_registration_flag_defaults_to_closed():
    assert settings.OPEN_REGISTRATION is False


async def test_invite_registration_still_succeeds_when_registration_is_closed(
    client,
    db_session: AsyncSession,
    test_user: User,
    monkeypatch,
):
    monkeypatch.setitem(settings.__dict__, "OPEN_REGISTRATION", False)

    async def allowed_rate_limit(request, limit, prefix):
        return None

    monkeypatch.setattr(auth_router, "check_rate_limit", allowed_rate_limit, raising=False)
    invitation_token = await _create_invitation(db_session, test_user)

    response = await client.post(
        INVITE_REGISTER_URL,
        json={
            "token": invitation_token,
            "email": "closed-invite@example.com",
            "password": PUBLIC_PASSWORD,
        },
    )

    assert response.status_code == 201
    assert response.json()["user"]["email"] == "closed-invite@example.com"
    assert response.json()["user"]["site_role"] == "normal"


async def test_invite_validation_still_returns_valid_invitation(
    client,
    db_session: AsyncSession,
    test_user: User,
    monkeypatch,
):
    from app.middleware import rate_limit as rate_limit_module

    async def allowed_rate_limit(request, limit, prefix):
        return None

    monkeypatch.setattr(rate_limit_module, "check_rate_limit", allowed_rate_limit)
    invitation_token = await _create_invitation(db_session, test_user)

    response = await client.get(
        "/api/auth/invite/validate",
        params={"token": invitation_token},
    )

    assert response.status_code == 200
    assert response.json()["valid"] is True
    assert response.json()["site_role"] == "normal"


async def test_existing_user_login_flow_still_authenticates(
    client,
    db_session: AsyncSession,
    monkeypatch,
):
    from app.middleware import rate_limit as rate_limit_module

    async def allowed_rate_limit(request, limit, prefix):
        return None

    monkeypatch.setattr(rate_limit_module, "check_rate_limit", allowed_rate_limit)
    user = User(
        email="login@example.com",
        password_hash=hash_password(PUBLIC_PASSWORD),
        is_active=True,
    )
    db_session.add(user)
    await db_session.commit()

    response = await client.post(
        "/api/auth/login",
        json={
            "email": "login@example.com",
            "password": PUBLIC_PASSWORD,
        },
    )

    assert response.status_code == 200
    assert response.json()["user"]["email"] == "login@example.com"
