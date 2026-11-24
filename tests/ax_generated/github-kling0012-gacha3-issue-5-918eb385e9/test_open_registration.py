"""Public registration access control tests."""

from datetime import datetime, timedelta, timezone

from app.config import settings
from app.models.invitation import InvitationToken


async def test_standard_registration_is_forbidden_when_registration_is_closed(
    client,
    monkeypatch,
):
    monkeypatch.setitem(settings.__dict__, "OPEN_REGISTRATION", False)

    response = await client.post(
        "/api/auth/register",
        json={"email": "standard@example.com", "password": "example-password", "agree_terms": True},
    )

    assert response.status_code == 403
    assert response.json()["detail"] == "新規登録は受け付けていません"


async def test_invite_registration_succeeds_even_when_registration_is_closed(
    client,
    db_session,
    test_user,
    monkeypatch,
):
    monkeypatch.setitem(settings.__dict__, "OPEN_REGISTRATION", False)
    invitation = InvitationToken(
        token="example-invite-token",
        site_role="normal",
        created_by=test_user.id,
        expires_at=datetime.now(timezone.utc) + timedelta(days=1),
    )
    db_session.add(invitation)
    await db_session.commit()

    response = await client.post(
        "/api/auth/invite/register",
        json={
            "token": "example-invite-token",
            "email": "invited@example.com",
            "password": "example-password", "agree_terms": True,
        },
    )

    assert response.status_code == 201
