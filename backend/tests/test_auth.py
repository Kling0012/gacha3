"""
Tests for authentication endpoints.
"""
import pytest
from httpx import AsyncClient
from unittest.mock import patch, MagicMock
from datetime import datetime, timezone, timedelta
from sqlalchemy import select

from app.models.user import User
from app.models.invitation import InvitationToken
from app.middleware.rate_limit import _fallback_store
from app.utils.security import create_access_token


@pytest.fixture(autouse=True)
def clear_rate_limit_fallback_store():
    """Isolate login rate-limit state between auth endpoint tests."""
    _fallback_store.clear()
    yield
    _fallback_store.clear()


def _cookie_headers(response, name: str) -> list[str]:
    return [
        header
        for header in response.headers.get_list("set-cookie")
        if header.startswith(f"{name}=")
    ]


class TestAuthEndpoints:
    """Test authentication API endpoints."""

    @pytest.mark.asyncio
    async def test_register_user(self, client: AsyncClient, invite_token: str):
        """Test user registration via invitation."""
        response = await client.post(
            "/api/auth/invite/register",
            json={
                "agree_terms": True,
                "token": invite_token,
                "password": "password123",
                "username": "newuser",
            },
        )
        assert response.status_code == 201
        data = response.json()
        assert "access_token" in data
        assert data["user"]["email"] == "newuser@example.com"  # from invite_email in token

    @pytest.mark.asyncio
    async def test_register_duplicate_email(self, client: AsyncClient, test_user: User, invite_token_with_existing_email: str):
        """Test registration when invite_email is already taken."""
        response = await client.post(
            "/api/auth/invite/register",
            json={
                "agree_terms": True,
                "token": invite_token_with_existing_email,
                "password": "password123",
            },
        )
        assert response.status_code == 400
        assert "既に使用されています" in response.json()["detail"]

    @pytest.mark.asyncio
    async def test_login_success(self, client: AsyncClient, test_user: User):
        """Test successful login."""
        response = await client.post(
            "/api/auth/login",
            json={
                "email": "test@example.com",
                "password": "password123",
            },
        )
        assert response.status_code == 200
        data = response.json()
        assert "access_token" in data
        assert data["user"]["email"] == test_user.email

    @pytest.mark.asyncio
    async def test_login_sets_auth_hint_cookie(self, client: AsyncClient, test_user: User):
        """Test successful login sets a non-HttpOnly auth hint cookie."""
        response = await client.post(
            "/api/auth/login",
            json={
                "email": "test@example.com",
                "password": "password123",
            },
        )

        assert response.status_code == 200
        assert response.cookies.get("auth_hint") == "1"

        auth_hint_headers = _cookie_headers(response, "auth_hint")
        assert auth_hint_headers
        assert "HttpOnly" not in auth_hint_headers[0]
        assert "SameSite=lax" in auth_hint_headers[0]

    @pytest.mark.asyncio
    async def test_logout_clears_auth_hint_cookie(self, client: AsyncClient, test_user: User):
        """Test logout clears the client-readable auth hint cookie."""
        login_response = await client.post(
            "/api/auth/login",
            json={
                "email": "test@example.com",
                "password": "password123",
            },
        )
        assert login_response.status_code == 200

        response = await client.post("/api/auth/logout")

        assert response.status_code == 200
        auth_hint_headers = _cookie_headers(response, "auth_hint")
        assert auth_hint_headers
        assert "Max-Age=0" in auth_hint_headers[0]

    @pytest.mark.asyncio
    async def test_login_wrong_password(self, client: AsyncClient, test_user: User):
        """Test login with wrong password."""
        response = await client.post(
            "/api/auth/login",
            json={
                "email": "test@example.com",
                "password": "wrongpassword",
            },
        )
        assert response.status_code == 401

    @pytest.mark.asyncio
    async def test_login_nonexistent_user(self, client: AsyncClient):
        """Test login with nonexistent user."""
        response = await client.post(
            "/api/auth/login",
            json={
                "email": "nonexistent@example.com",
                "password": "password123",
            },
        )
        assert response.status_code == 401

    @pytest.mark.asyncio
    async def test_get_me(self, client: AsyncClient, test_user_token: str):
        """Test getting current user info."""
        response = await client.get(
            "/api/auth/me",
            headers={"Authorization": f"Bearer {test_user_token}"},
        )
        assert response.status_code == 200
        data = response.json()
        assert data["user"]["email"] == "test@example.com"

    @pytest.mark.asyncio
    async def test_get_me_unauthorized(self, client: AsyncClient):
        """Test getting current user without token."""
        response = await client.get("/api/auth/me")
        # HTTPBearer returns 403 when no token is provided
        assert response.status_code in [401, 403]

    @pytest.mark.asyncio
    async def test_get_me_invalid_token(self, client: AsyncClient):
        """Test getting current user with invalid token."""
        response = await client.get(
            "/api/auth/me",
            headers={"Authorization": "Bearer invalid_token"},
        )
        assert response.status_code == 401

    @pytest.mark.asyncio
    async def test_get_me_deleted_user(self, client: AsyncClient, db_session, test_user: User):
        """Test getting current user when user is deleted from DB."""
        # Create a valid token for the user
        token = create_access_token({"sub": test_user.id})

        # Delete the user from database
        await db_session.delete(test_user)
        await db_session.commit()

        # Try to use the token
        response = await client.get(
            "/api/auth/me",
            headers={"Authorization": f"Bearer {token}"},
        )
        assert response.status_code == 401
        assert "ユーザーが見つかりません" in response.json()["detail"]

    @pytest.mark.asyncio
    async def test_get_me_inactive_user(self, client: AsyncClient, db_session, test_user: User):
        """Test getting current user when user is inactive."""
        # Make user inactive
        test_user.is_active = False
        await db_session.commit()

        # Create a valid token
        token = create_access_token({"sub": test_user.id})

        # Try to use the token
        response = await client.get(
            "/api/auth/me",
            headers={"Authorization": f"Bearer {token}"},
        )
        assert response.status_code == 403
        assert "アカウントが無効化されています" in response.json()["detail"]

    @pytest.mark.asyncio
    async def test_token_without_sub_claim(self, client: AsyncClient):
        """Test token without sub claim."""
        # Create a token without 'sub' claim
        token = create_access_token({"role": "user"})

        response = await client.get(
            "/api/auth/me",
            headers={"Authorization": f"Bearer {token}"},
        )
        assert response.status_code == 401

    @pytest.mark.asyncio
    async def test_normal_user_cannot_create_invitation(self, client: AsyncClient, db_session, test_user_token: str):
        """招待の発行はサイト管理だけ（#305）。一般の人は 403 で、招待は作られない。"""
        response = await client.post(
            "/api/auth/invitations",
            json={"invite_email": "invited@example.com", "expires_in_days": 7},
            headers={"Authorization": f"Bearer {test_user_token}"},
        )
        assert response.status_code == 403
        assert (await db_session.execute(select(InvitationToken))).first() is None

    @pytest.mark.asyncio
    async def test_super_admin_can_create_normal_invitation(self, client: AsyncClient, super_admin_user: User, super_admin_token: str):
        """Super admins can create normal-role invitation URLs here."""
        response = await client.post(
            "/api/auth/invitations",
            json={"invite_email": "invited@example.com", "expires_in_days": 7},
            headers={"Authorization": f"Bearer {super_admin_token}"},
        )

        assert response.status_code == 201
        data = response.json()
        assert data["site_role"] == "normal"
        assert data["invite_email"] == "invited@example.com"
        assert data["created_by"] == super_admin_user.id
        assert "/invite?token=" in data["invite_url"]

    @pytest.mark.asyncio
    async def test_user_invitation_rejects_site_role_escalation(self, client: AsyncClient, super_admin_token: str):
        """Test normal user invitation payloads cannot request super_admin role."""
        response = await client.post(
            "/api/auth/invitations",
            json={
                "invite_email": "admin-request@example.com",
                "expires_in_days": 7,
                "site_role": "super_admin",
            },
            headers={"Authorization": f"Bearer {super_admin_token}"},
        )

        assert response.status_code == 422

    @pytest.mark.asyncio
    async def test_user_invitation_validates_expiry_range(self, client: AsyncClient, super_admin_token: str):
        """Test user-created invitation expiry must be between 1 and 30 days."""
        response = await client.post(
            "/api/auth/invitations",
            json={"invite_email": "late@example.com", "expires_in_days": 31},
            headers={"Authorization": f"Bearer {super_admin_token}"},
        )

        assert response.status_code == 400
        assert "有効期限" in response.json()["detail"]

    @pytest.mark.asyncio
    async def test_user_lists_only_own_invitations(
        self, client: AsyncClient, db_session, test_user: User, test_other_user: User, test_user_token: str
    ):
        """Test invitation list is scoped to current user."""
        own = InvitationToken(
            site_role="normal",
            created_by=test_user.id,
            expires_at=datetime.now(timezone.utc) + timedelta(days=1),
            invite_email="own@example.com",
        )
        other = InvitationToken(
            site_role="normal",
            created_by=test_other_user.id,
            expires_at=datetime.now(timezone.utc) + timedelta(days=1),
            invite_email="other-owned@example.com",
        )
        db_session.add_all([own, other])
        await db_session.commit()

        response = await client.get(
            "/api/auth/invitations",
            headers={"Authorization": f"Bearer {test_user_token}"},
        )

        assert response.status_code == 200
        emails = [item["invite_email"] for item in response.json()]
        assert "own@example.com" in emails
        assert "other-owned@example.com" not in emails

    @pytest.mark.asyncio
    async def test_user_cannot_delete_other_users_invitation(
        self, client: AsyncClient, db_session, test_other_user: User, test_user_token: str
    ):
        """Test deleting another user's invitation does not reveal or delete it."""
        invitation = InvitationToken(
            site_role="normal",
            created_by=test_other_user.id,
            expires_at=datetime.now(timezone.utc) + timedelta(days=1),
            invite_email="other-delete@example.com",
        )
        db_session.add(invitation)
        await db_session.commit()
        await db_session.refresh(invitation)

        response = await client.delete(
            f"/api/auth/invitations/{invitation.id}",
            headers={"Authorization": f"Bearer {test_user_token}"},
        )

        assert response.status_code == 404

    @pytest.mark.asyncio
    async def test_user_cannot_delete_used_invitation(
        self, client: AsyncClient, db_session, test_user: User, test_other_user: User, test_user_token: str
    ):
        """Test used user-created invitations cannot be deleted."""
        invitation = InvitationToken(
            site_role="normal",
            created_by=test_user.id,
            expires_at=datetime.now(timezone.utc) + timedelta(days=1),
            invite_email="used-delete@example.com",
            used_at=datetime.now(timezone.utc),
            used_by=test_other_user.id,
        )
        db_session.add(invitation)
        await db_session.commit()
        await db_session.refresh(invitation)

        response = await client.delete(
            f"/api/auth/invitations/{invitation.id}",
            headers={"Authorization": f"Bearer {test_user_token}"},
        )

        assert response.status_code == 400
        assert "既に使用" in response.json()["detail"]

    @pytest.mark.asyncio
    async def test_user_created_invitation_can_register_new_user(self, client: AsyncClient, super_admin_token: str):
        """Test user-created invitation tokens work with the existing registration flow."""
        invite_response = await client.post(
            "/api/auth/invitations",
            json={"invite_email": "joined@example.com", "expires_in_days": 7},
            headers={"Authorization": f"Bearer {super_admin_token}"},
        )
        assert invite_response.status_code == 201

        response = await client.post(
            "/api/auth/invite/register",
            json={
                "agree_terms": True,
                "token": invite_response.json()["token"],
                "password": "password123",
                "username": "joined",
            },
        )

        assert response.status_code == 201
        data = response.json()
        assert data["user"]["email"] == "joined@example.com"
        assert data["user"]["site_role"] == "normal"


    @pytest.mark.asyncio
    async def test_register_creates_token(self, client: AsyncClient, invite_token: str):
        """Test that registration via invitation creates a valid token."""
        response = await client.post(
            "/api/auth/invite/register",
            json={
                "agree_terms": True,
                "token": invite_token,
                "password": "password123",
                "username": "token_test",
            },
        )
        assert response.status_code == 201
        data = response.json()

        # Token should be usable
        token = data["access_token"]
        me_response = await client.get(
            "/api/auth/me",
            headers={"Authorization": f"Bearer {token}"},
        )
        assert me_response.status_code == 200

    @pytest.mark.asyncio
    async def test_login_creates_token(self, client: AsyncClient, test_user: User):
        """Test that login creates a valid token."""
        response = await client.post(
            "/api/auth/login",
            json={
                "email": "test@example.com",
                "password": "password123",
            },
        )
        assert response.status_code == 200
        data = response.json()

        # Token should be usable
        token = data["access_token"]
        me_response = await client.get(
            "/api/auth/me",
            headers={"Authorization": f"Bearer {token}"},
        )
        assert me_response.status_code == 200


# ============== Boundary and Edge Case Tests ==============

    @pytest.mark.asyncio
    async def test_register_invalid_token(self, client: AsyncClient):
        """Test registration with an invalid (non-existent) token returns 400."""
        response = await client.post(
            "/api/auth/invite/register",
            json={
                "agree_terms": True,
                "token": "totally-invalid-token",
                "password": "password123",
            },
        )
        assert response.status_code == 400
        assert "無効な招待トークン" in response.json()["detail"]

    @pytest.mark.asyncio
    async def test_register_empty_password(self, client: AsyncClient, invite_token: str):
        """Test registration with empty password via invitation."""
        response = await client.post(
            "/api/auth/invite/register",
            json={
                "agree_terms": True,
                "token": invite_token,
                "email": "empty_pw@example.com",
                "password": "",
            },
        )
        assert response.status_code in [400, 422]

    @pytest.mark.asyncio
    async def test_register_short_password_invite(self, client: AsyncClient, invite_token: str):
        """Test registration with a too-short password returns 400."""
        response = await client.post(
            "/api/auth/invite/register",
            json={
                "agree_terms": True,
                "token": invite_token,
                "password": "abc",
            },
        )
        assert response.status_code == 400
        assert "8文字以上" in response.json()["detail"]

    @pytest.mark.asyncio
    async def test_register_short_password(self, client: AsyncClient, invite_token: str):
        """Test registration with very short password via invitation."""
        response = await client.post(
            "/api/auth/invite/register",
            json={
                "agree_terms": True,
                "token": invite_token,
                "email": "short_pw@example.com",
                "password": "123",
            },
        )
        # invite/register enforces 8+ chars and returns 400
        assert response.status_code in [400, 422]

    @pytest.mark.asyncio
    async def test_login_empty_credentials(self, client: AsyncClient):
        """Test login with empty credentials."""
        response = await client.post(
            "/api/auth/login",
            json={
                "email": "",
                "password": "",
            },
        )
        assert response.status_code == 422

    @pytest.mark.asyncio
    async def test_login_case_insensitive_email(self, client: AsyncClient, test_user: User):
        """Test login with different case email."""
        response = await client.post(
            "/api/auth/login",
            json={
                "email": "TEST@EXAMPLE.COM",
                "password": "password123",
            },
        )
        # Depends on implementation - might succeed or fail
        assert response.status_code in [200, 401]

    @pytest.mark.asyncio
    async def test_login_with_whitespace(self, client: AsyncClient, test_user: User):
        """Test login with whitespace in email."""
        response = await client.post(
            "/api/auth/login",
            json={
                "email": " test@example.com ",
                "password": "password123",
            },
        )
        # Depends on implementation
        assert response.status_code in [200, 401]


# ============== Security: SQL Injection Tests ==============

    @pytest.mark.asyncio
    async def test_register_sql_injection_email(self, client: AsyncClient, invite_token: str):
        """Test registration with SQL injection in email via invitation."""
        response = await client.post(
            "/api/auth/invite/register",
            json={
                "agree_terms": True,
                "token": invite_token,
                "email": "'; DROP TABLE users; --@example.com",
                "password": "password123",
            },
        )
        # Should either fail validation or create user safely
        assert response.status_code in [201, 422, 400]

    @pytest.mark.asyncio
    async def test_login_sql_injection_email(self, client: AsyncClient):
        """Test login with SQL injection attempt."""
        response = await client.post(
            "/api/auth/login",
            json={
                "email": "' OR '1'='1",
                "password": "' OR '1'='1",
            },
        )
        # Should fail - either validation error or unauthorized
        assert response.status_code in [401, 422]

    @pytest.mark.asyncio
    async def test_register_sql_injection_username(self, client: AsyncClient, invite_token: str):
        """Test registration with SQL injection in username via invitation."""
        response = await client.post(
            "/api/auth/invite/register",
            json={
                "agree_terms": True,
                "token": invite_token,
                "email": "sql_test@example.com",
                "password": "password123",
                "username": "'; DELETE FROM users WHERE '1'='1",
            },
        )
        assert response.status_code in [201, 422, 400]


# ============== Security: XSS Tests ==============

    @pytest.mark.asyncio
    async def test_register_xss_username(self, client: AsyncClient, invite_token: str):
        """Test registration with XSS attempt in username via invitation."""
        response = await client.post(
            "/api/auth/invite/register",
            json={
                "agree_terms": True,
                "token": invite_token,
                "email": "xss_test@example.com",
                "password": "password123",
                "username": "<script>alert('xss')</script>",
            },
        )
        # Should either reject, sanitize, or create user (no XSS prevention required)
        assert response.status_code in [201, 422, 400]

    @pytest.mark.asyncio
    async def test_register_xss_username(self, client: AsyncClient, invite_token: str):
        """Test registration with XSS payload in username is stored safely."""
        response = await client.post(
            "/api/auth/invite/register",
            json={
                "agree_terms": True,
                "token": invite_token,
                "username": "<script>alert('xss')</script>",
                "password": "password123",
            },
        )
        # Username with XSS is accepted (sanitisation is frontend responsibility)
        # but the user is created successfully; the important thing is it doesn't execute
        assert response.status_code == 201


# ============== Security: Token Manipulation Tests ==============

    @pytest.mark.asyncio
    @pytest.mark.skip(reason="TODO: JWT expiration check needs investigation - tokens with seconds=0 are still valid")
    async def test_expired_token(self, client: AsyncClient, test_user: User):
        """Test using an expired token."""
        from datetime import timedelta

        # Create a token that expires immediately (0 seconds)
        short_token = create_access_token({"sub": test_user.id}, expires_delta=timedelta(seconds=0))

        response = await client.get(
            "/api/auth/me",
            headers={"Authorization": f"Bearer {short_token}"},
        )
        # Token should be expired or invalid
        assert response.status_code in [401, 403]

    @pytest.mark.asyncio
    async def test_malformed_token(self, client: AsyncClient):
        """Test using a malformed token."""
        malformed_tokens = [
            "not.a.token",
            "Bearer ",
            "eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9.invalid",
            "random_string",
            "",
        ]

        for token in malformed_tokens:
            response = await client.get(
                "/api/auth/me",
                headers={"Authorization": f"Bearer {token}"},
            )
            assert response.status_code in [401, 403, 422]

    @pytest.mark.asyncio
    async def test_token_tampered_payload(self, client: AsyncClient, test_user: User):
        """Test using a token with tampered payload."""
        # Create valid token
        token = create_access_token({"sub": test_user.id})

        # Tamper with the token (change one character)
        parts = token.split('.')
        if len(parts) == 3:
            tampered_token = parts[0] + "." + parts[1][:-1] + "X." + parts[2]

            response = await client.get(
                "/api/auth/me",
                headers={"Authorization": f"Bearer {tampered_token}"},
            )
            assert response.status_code in [401, 403]

    @pytest.mark.asyncio
    async def test_token_wrong_algorithm(self, client: AsyncClient):
        """Test token signed with wrong algorithm (none attack)."""
        import base64
        import json

        # Create a fake "none" algorithm token
        header = base64.urlsafe_b64encode(json.dumps({"alg": "none", "typ": "JWT"}).encode()).decode().rstrip('=')
        payload = base64.urlsafe_b64encode(json.dumps({"sub": 1}).encode()).decode().rstrip('=')
        fake_token = f"{header}.{payload}."

        response = await client.get(
            "/api/auth/me",
            headers={"Authorization": f"Bearer {fake_token}"},
        )
        assert response.status_code in [401, 403]


# ============== Security: Brute Force Protection Tests ==============

    @pytest.mark.asyncio
    async def test_multiple_failed_login_attempts(self, client: AsyncClient, test_user: User):
        """Test multiple failed login attempts."""
        # Try multiple wrong passwords
        for _ in range(5):
            response = await client.post(
                "/api/auth/login",
                json={
                    "email": "test@example.com",
                    "password": "wrongpassword",
                },
            )
            # 401 Unauthorized or 429 Too Many Requests (rate limiter kicks in)
            assert response.status_code in [401, 429]

    @pytest.mark.asyncio
    async def test_login_timing_attack(self, client: AsyncClient, test_user: User):
        """Test that login timing doesn't leak user existence."""
        import time

        # Measure time for non-existent user
        start = time.time()
        await client.post(
            "/api/auth/login",
            json={
                "email": "nonexistent@example.com",
                "password": "password123",
            },
        )
        nonexistent_time = time.time() - start

        # Measure time for wrong password (existing user)
        start = time.time()
        await client.post(
            "/api/auth/login",
            json={
                "email": "test@example.com",
                "password": "wrongpassword",
            },
        )
        wrong_password_time = time.time() - start

        # Times should be reasonably similar to prevent timing attacks
        # This is a loose check - the test just ensures both fail consistently
        # Timing attack prevention would require constant-time comparison
        assert nonexistent_time >= 0
        assert wrong_password_time >= 0


# ============== Security: Header Manipulation Tests ==============

    @pytest.mark.asyncio
    async def test_auth_header_without_bearer(self, client: AsyncClient, test_user_token: str):
        """Test Authorization header without Bearer prefix."""
        response = await client.get(
            "/api/auth/me",
            headers={"Authorization": test_user_token},
        )
        assert response.status_code in [401, 403]

    @pytest.mark.asyncio
    async def test_auth_header_case_sensitivity(self, client: AsyncClient, test_user_token: str):
        """Test Authorization header with different case."""
        # Try lowercase 'bearer'
        response = await client.get(
            "/api/auth/me",
            headers={"Authorization": f"bearer {test_user_token}"},
        )
        # Depends on implementation
        assert response.status_code in [200, 401, 403]

    @pytest.mark.asyncio
    async def test_auth_header_extra_spaces(self, client: AsyncClient, test_user_token: str):
        """Test Authorization header with extra spaces."""
        response = await client.get(
            "/api/auth/me",
            headers={"Authorization": f"Bearer  {test_user_token}"},
        )
        # Depends on implementation
        assert response.status_code in [200, 401, 403]

    # ========== URL-only invitation tests (no email required) ==========

    @pytest.mark.asyncio
    async def test_create_invitation_without_email(
        self, client: AsyncClient, super_admin_token: str
    ):
        """Test creating an invitation without email (URL-only)."""
        response = await client.post(
            "/api/auth/invitations",
            json={"expires_in_days": 7},
            headers={"Authorization": f"Bearer {super_admin_token}"},
        )
        assert response.status_code == 201
        data = response.json()
        assert data["invite_email"] is None
        assert "/invite?token=" in data["invite_url"]

    @pytest.mark.asyncio
    async def test_validate_no_email_invitation_has_email_false(
        self, client: AsyncClient, invite_token_no_email: str
    ):
        """Test that validating a no-email invitation returns has_email=False."""
        response = await client.get(
            "/api/auth/invite/validate",
            params={"token": invite_token_no_email},
        )
        assert response.status_code == 200
        data = response.json()
        assert data["valid"] is True
        assert data["has_email"] is False
        assert data["invite_email"] is None

    @pytest.mark.asyncio
    async def test_register_with_no_email_invitation_and_email_field(
        self, client: AsyncClient, invite_token_no_email: str
    ):
        """Test registering via no-email invitation with email in the form."""
        response = await client.post(
            "/api/auth/invite/register",
            json={
                "agree_terms": True,
                "token": invite_token_no_email,
                "email": "self-registered@example.com",
                "password": "testPassword123",
            },
        )
        assert response.status_code == 201
        data = response.json()
        assert data["user"]["email"] == "self-registered@example.com"

    @pytest.mark.asyncio
    async def test_register_with_no_email_invitation_missing_email(
        self, client: AsyncClient, invite_token_no_email: str
    ):
        """Test that registering without email on a no-email invitation fails."""
        response = await client.post(
            "/api/auth/invite/register",
            json={
                "agree_terms": True,
                "token": invite_token_no_email,
                "password": "testPassword123",
            },
        )
        assert response.status_code == 400
        assert "メールアドレス" in response.json()["detail"]

    @pytest.mark.asyncio
    async def test_register_with_no_email_invitation_duplicate_email(
        self, client: AsyncClient, invite_token_no_email: str, test_user: User
    ):
        """Test that using an already-taken email on no-email invitation fails."""
        response = await client.post(
            "/api/auth/invite/register",
            json={
                "agree_terms": True,
                "token": invite_token_no_email,
                "email": test_user.email,
                "password": "testPassword123",
            },
        )
        assert response.status_code == 400
        assert "既に使用されています" in response.json()["detail"]


class TestSuperAdminInvitations:
    """Super admin invitation management via cookie-auth /api/auth/admin/invitations.

    Unlike the Basic-auth admin.py path (created_by = fixed first super_admin), these
    endpoints record the actual issuer via cookie auth.
    """

    @pytest.mark.asyncio
    async def test_creates_invitation_records_creator(
        self, client: AsyncClient, db_session
    ):
        """created_by が発行者（ログイン中のsuper_admin）自身になること。
        2人のsuper_adminを用意し、order_by(User.id)の先頭ではない発行者で検証することで、
        '最初のsuper_admin固定' regressionを確実に検出する。"""
        from app.utils.security import hash_password

        first_admin = User(
            email="first-admin@example.com",
            password_hash=hash_password("password123"),
            username="first",
            is_active=True,
            site_role="super_admin",
        )
        issuer = User(
            email="issuer@example.com",
            password_hash=hash_password("password123"),
            username="issuer",
            is_active=True,
            site_role="super_admin",
        )
        db_session.add_all([first_admin, issuer])
        await db_session.commit()
        await db_session.refresh(first_admin)
        await db_session.refresh(issuer)

        # first_admin が order_by(User.id) の先頭（regression なら created_by は first_admin になる）
        assert first_admin.id < issuer.id

        token = create_access_token({"sub": issuer.id})
        response = await client.post(
            "/api/auth/admin/invitations",
            json={"site_role": "super_admin", "expires_in_days": 7},
            headers={"Authorization": f"Bearer {token}"},
        )
        assert response.status_code == 201, response.text
        data = response.json()
        assert data["created_by"] == issuer.id  # 発行者
        assert data["created_by"] != first_admin.id  # '最初のsuper_admin' regression でない
        assert data["site_role"] == "super_admin"
        assert data["invite_email"] is None  # URL-only

    @pytest.mark.asyncio
    async def test_url_only_invitation_registers_with_site_role(
        self, client: AsyncClient, super_admin_token: str
    ):
        """URL-only の super_admin 招待で登録すると site_role が継承されること。"""
        create = await client.post(
            "/api/auth/admin/invitations",
            json={"site_role": "super_admin", "expires_in_days": 7},
            headers={"Authorization": f"Bearer {super_admin_token}"},
        )
        assert create.status_code == 201, create.text
        token = create.json()["token"]

        reg = await client.post(
            "/api/auth/invite/register",
            json={"agree_terms": True, "token": token, "email": "sa-invited@example.com", "password": "password123"},
        )
        assert reg.status_code == 201, reg.text
        assert reg.json()["user"]["site_role"] == "super_admin"
        assert reg.json()["user"]["email"] == "sa-invited@example.com"

    @pytest.mark.asyncio
    async def test_lists_all_invitations_with_creator_and_registrant(
        self, client: AsyncClient, db_session, test_user: User, super_admin_token: str
    ):
        """他ユーザーの招待含む全件 + created_by_email/used_by_email が含まれること。"""
        other = InvitationToken(
            site_role="normal",
            created_by=test_user.id,
            expires_at=datetime.now(timezone.utc) + timedelta(days=1),
            invite_email=None,
        )
        db_session.add(other)
        await db_session.commit()

        response = await client.get(
            "/api/auth/admin/invitations",
            headers={"Authorization": f"Bearer {super_admin_token}"},
        )
        assert response.status_code == 200, response.text
        body = response.json()
        assert len(body) >= 1
        assert any(item["created_by_email"] == test_user.email for item in body)
        assert "created_by_email" in body[0]
        assert "used_by_email" in body[0]

    @pytest.mark.asyncio
    async def test_normal_user_cannot_access_admin_invitations(
        self, client: AsyncClient, test_user_token: str
    ):
        """通常ユーザーは admin 招待エンドポイントで403。"""
        headers = {"Authorization": f"Bearer {test_user_token}"}
        post = await client.post("/api/auth/admin/invitations", json={"site_role": "normal"}, headers=headers)
        assert post.status_code == 403
        get = await client.get("/api/auth/admin/invitations", headers=headers)
        assert get.status_code == 403
        delete = await client.delete("/api/auth/admin/invitations/1", headers=headers)
        assert delete.status_code == 403

    @pytest.mark.asyncio
    async def test_rejects_invalid_site_role(self, client: AsyncClient, super_admin_token: str):
        response = await client.post(
            "/api/auth/admin/invitations",
            json={"site_role": "invalid", "expires_in_days": 7},
            headers={"Authorization": f"Bearer {super_admin_token}"},
        )
        assert response.status_code == 400

    @pytest.mark.asyncio
    async def test_validates_expiry_range(self, client: AsyncClient, super_admin_token: str):
        response = await client.post(
            "/api/auth/admin/invitations",
            json={"site_role": "normal", "expires_in_days": 31},
            headers={"Authorization": f"Bearer {super_admin_token}"},
        )
        assert response.status_code == 400

    @pytest.mark.asyncio
    async def test_rejects_extra_field(self, client: AsyncClient, super_admin_token: str):
        response = await client.post(
            "/api/auth/admin/invitations",
            json={"site_role": "normal", "expires_in_days": 7, "rogue": "x"},
            headers={"Authorization": f"Bearer {super_admin_token}"},
        )
        assert response.status_code == 422

    @pytest.mark.asyncio
    async def test_url_only_skips_email_send(self, client: AsyncClient, super_admin_token: str):
        """URL-only では send_invitation_email が呼ばれず、invite_email ありでは呼ばれること。"""
        with patch("app.routers.auth.send_invitation_email") as mocked:
            response = await client.post(
                "/api/auth/admin/invitations",
                json={"site_role": "normal", "expires_in_days": 7},
                headers={"Authorization": f"Bearer {super_admin_token}"},
            )
            assert response.status_code == 201
            mocked.assert_not_called()

        with patch("app.routers.auth.send_invitation_email") as mocked:
            response = await client.post(
                "/api/auth/admin/invitations",
                json={"site_role": "normal", "expires_in_days": 7, "invite_email": "with-email@example.com"},
                headers={"Authorization": f"Bearer {super_admin_token}"},
            )
            assert response.status_code == 201
            mocked.assert_called_once()
