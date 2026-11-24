from datetime import datetime, timedelta, timezone

import pytest
from fastapi import HTTPException
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import settings
from app.models.invitation import InvitationToken
from app.models.user import User
from app.routers import auth as auth_router


REGISTER_URL = "/api/auth/invite/register"
REGISTER_LIMIT = 7
INVITE_TOKEN = "example-invite-token"
PASSWORD = "example-password"


async def _create_invitation(db_session: AsyncSession, test_user: User) -> InvitationToken:
    invitation = InvitationToken(
        token=INVITE_TOKEN,
        site_role="normal",
        created_by=test_user.id,
        expires_at=datetime.now(timezone.utc) + timedelta(days=1),
        invite_email="newuser@example.com",
    )
    db_session.add(invitation)
    await db_session.commit()
    await db_session.refresh(invitation)
    return invitation


def _register_payload() -> dict:
    return {
        "token": INVITE_TOKEN,
        "password": PASSWORD, "agree_terms": True,
        "username": "ratelimited-user",
    }


@pytest.mark.asyncio
async def test_register_calls_rate_limit_helper_with_configured_limit(
    client,
    monkeypatch: pytest.MonkeyPatch,
):
    calls = []

    async def check_rate_limit(request, limit, prefix):
        calls.append((request, limit, prefix))

    monkeypatch.setitem(settings.__dict__, "REGISTER_RATE_LIMIT_PER_MINUTE", REGISTER_LIMIT)
    monkeypatch.setattr(
        auth_router,
        "check_rate_limit",
        check_rate_limit,
        raising=False,
    )

    response = await client.post(REGISTER_URL, json=_register_payload())

    assert response.status_code == 400
    assert len(calls) == 1
    assert calls[0][1:] == (REGISTER_LIMIT, "register")


@pytest.mark.asyncio
async def test_register_rate_limit_exceeded_returns_429_without_consuming_invitation(
    client,
    db_session: AsyncSession,
    test_user: User,
    monkeypatch: pytest.MonkeyPatch,
):
    invitation = await _create_invitation(db_session, test_user)

    async def check_rate_limit(request, limit, prefix):
        raise HTTPException(status_code=429, detail="registration limit exceeded")

    monkeypatch.setitem(settings.__dict__, "REGISTER_RATE_LIMIT_PER_MINUTE", REGISTER_LIMIT)
    monkeypatch.setattr(
        auth_router,
        "check_rate_limit",
        check_rate_limit,
        raising=False,
    )

    response = await client.post(REGISTER_URL, json=_register_payload())
    await db_session.refresh(invitation)
    result = await db_session.execute(select(User).where(User.email == invitation.invite_email))

    assert response.status_code == 429
    assert response.json()["detail"] == "registration limit exceeded"
    assert invitation.used_at is None
    assert invitation.used_by is None
    assert result.scalar_one_or_none() is None


@pytest.mark.asyncio
async def test_register_rate_limit_permitted_completes_registration(
    client,
    db_session: AsyncSession,
    test_user: User,
    monkeypatch: pytest.MonkeyPatch,
):
    invitation = await _create_invitation(db_session, test_user)

    async def check_rate_limit(request, limit, prefix):
        return None

    monkeypatch.setitem(settings.__dict__, "REGISTER_RATE_LIMIT_PER_MINUTE", REGISTER_LIMIT)
    monkeypatch.setattr(
        auth_router,
        "check_rate_limit",
        check_rate_limit,
        raising=False,
    )

    response = await client.post(REGISTER_URL, json=_register_payload())
    await db_session.refresh(invitation)

    assert response.status_code == 201
    assert invitation.used_at is not None


def test_registration_limit_leaves_existing_rate_limits_unchanged(
    monkeypatch: pytest.MonkeyPatch,
):
    monkeypatch.setitem(settings.__dict__, "REGISTER_RATE_LIMIT_PER_MINUTE", REGISTER_LIMIT)

    assert settings.LOGIN_RATE_LIMIT_PER_MINUTE == 10
    assert settings.DOWNLOAD_RATE_LIMIT_PER_MINUTE == 20
