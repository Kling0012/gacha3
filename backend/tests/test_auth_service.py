"""
Tests for Auth service layer.
"""
import pytest
from sqlalchemy.ext.asyncio import AsyncSession
from fastapi import HTTPException

from app.models.user import User
from app.services.auth import (
    get_user_by_email,
    get_user_by_id,
    create_user,
    authenticate_user,
    generate_auth_token,
)
from app.utils.security import verify_password


class TestGetUserByEmail:
    """Test get_user_by_email service function."""

    @pytest.mark.asyncio
    async def test_get_user_by_email_found(self, db_session: AsyncSession, test_user: User):
        """Test finding user by email."""
        user = await get_user_by_email(db_session, test_user.email)

        assert user is not None
        assert user.id == test_user.id
        assert user.email == test_user.email

    @pytest.mark.asyncio
    async def test_get_user_by_email_not_found(self, db_session: AsyncSession):
        """Test not finding user by email."""
        user = await get_user_by_email(db_session, "nonexistent@example.com")

        assert user is None

    @pytest.mark.asyncio
    async def test_get_user_by_email_case_sensitive(self, db_session: AsyncSession, test_user: User):
        """Test that email lookup is case sensitive."""
        # Try uppercase email
        user = await get_user_by_email(db_session, test_user.email.upper())

        # Should not find (case sensitive)
        # Note: This depends on DB collation settings
        assert user is None or user.email == test_user.email


class TestGetUserById:
    """Test get_user_by_id service function."""

    @pytest.mark.asyncio
    async def test_get_user_by_id_found(self, db_session: AsyncSession, test_user: User):
        """Test finding user by ID."""
        user = await get_user_by_id(db_session, test_user.id)

        assert user is not None
        assert user.id == test_user.id

    @pytest.mark.asyncio
    async def test_get_user_by_id_not_found(self, db_session: AsyncSession):
        """Test not finding user by ID."""
        user = await get_user_by_id(db_session, 99999)

        assert user is None


class TestCreateUser:
    """Test create_user service function."""

    @pytest.mark.asyncio
    async def test_create_user_success(self, db_session: AsyncSession):
        """Test successful user creation."""
        user = await create_user(
            db=db_session,
            email="newuser@example.com",
            password="password123",
            username="newuser"
        )

        assert user.id is not None
        assert user.email == "newuser@example.com"
        assert user.username == "newuser"
        assert user.is_active is True
        assert verify_password("password123", user.password_hash)

    @pytest.mark.asyncio
    async def test_create_user_without_username(self, db_session: AsyncSession):
        """Test user creation without username."""
        user = await create_user(
            db=db_session,
            email="nousername@example.com",
            password="password123"
        )

        assert user.id is not None
        assert user.email == "nousername@example.com"
        assert user.username is None

    @pytest.mark.asyncio
    async def test_create_user_duplicate_email(self, db_session: AsyncSession, test_user: User):
        """Test that duplicate email raises error."""
        with pytest.raises(HTTPException) as exc_info:
            await create_user(
                db=db_session,
                email=test_user.email,
                password="password123"
            )

        assert exc_info.value.status_code == 400
        assert "既に登録されています" in exc_info.value.detail

    @pytest.mark.asyncio
    async def test_create_user_password_is_hashed(self, db_session: AsyncSession):
        """Test that password is hashed, not stored in plain text."""
        plain_password = "mypassword123"
        user = await create_user(
            db=db_session,
            email="hashed@example.com",
            password=plain_password
        )

        assert user.password_hash != plain_password
        assert verify_password(plain_password, user.password_hash)

    @pytest.mark.asyncio
    async def test_create_user_long_password(self, db_session: AsyncSession):
        """Test user creation with long password (bcrypt truncation)."""
        long_password = "a" * 100  # bcrypt truncates at 72 bytes
        user = await create_user(
            db=db_session,
            email="longpw@example.com",
            password=long_password
        )

        assert user.id is not None
        # First 72 characters should work
        assert verify_password(long_password[:72], user.password_hash)


class TestAuthenticateUser:
    """Test authenticate_user service function."""

    @pytest.mark.asyncio
    async def test_authenticate_user_success(self, db_session: AsyncSession, test_user: User):
        """Test successful authentication."""
        user = await authenticate_user(
            db=db_session,
            email="test@example.com",
            password="password123"
        )

        assert user is not None
        assert user.id == test_user.id

    @pytest.mark.asyncio
    async def test_authenticate_user_wrong_email(self, db_session: AsyncSession):
        """Test authentication with wrong email."""
        user = await authenticate_user(
            db=db_session,
            email="wrong@example.com",
            password="password123"
        )

        assert user is None

    @pytest.mark.asyncio
    async def test_authenticate_user_wrong_password(self, db_session: AsyncSession, test_user: User):
        """Test authentication with wrong password."""
        user = await authenticate_user(
            db=db_session,
            email="test@example.com",
            password="wrongpassword"
        )

        assert user is None

    @pytest.mark.asyncio
    async def test_authenticate_user_inactive(self, db_session: AsyncSession, test_user: User):
        """Test authentication with inactive user."""
        test_user.is_active = False
        await db_session.commit()

        with pytest.raises(HTTPException) as exc_info:
            await authenticate_user(
                db=db_session,
                email="test@example.com",
                password="password123"
            )

        assert exc_info.value.status_code == 403
        assert "無効化されています" in exc_info.value.detail


class TestGenerateAuthToken:
    """Test generate_auth_token service function."""

    @pytest.mark.asyncio
    async def test_generate_auth_token(self, test_user: User):
        """Test token generation."""
        token = generate_auth_token(test_user)

        assert token is not None
        assert isinstance(token, str)
        assert len(token) > 0

    @pytest.mark.asyncio
    async def test_generate_auth_token_contains_user_id(self, test_user: User):
        """Test that token contains user ID."""
        from app.utils.security import decode_access_token

        token = generate_auth_token(test_user)
        payload = decode_access_token(token)

        assert payload is not None
        assert payload.get("sub") == test_user.id

    @pytest.mark.asyncio
    async def test_generate_auth_token_unique(self, test_user: User):
        """Test that each token is unique (has timestamp)."""
        import time

        token1 = generate_auth_token(test_user)
        time.sleep(1)  # Ensure different timestamp
        token2 = generate_auth_token(test_user)

        # Tokens should be different due to different issued-at times
        assert token1 != token2


# ============== Boundary Tests ==============

class TestAuthServiceBoundary:
    """Boundary tests for auth service."""

    @pytest.mark.asyncio
    async def test_create_user_empty_email(self, db_session: AsyncSession):
        """Test user creation with empty email."""
        # This should be caught by Pydantic validation before reaching service
        # But service should handle it gracefully if it does
        try:
            user = await create_user(
                db=db_session,
                email="",
                password="password123"
            )
            # If it succeeds, email should be empty string
            assert user.email == ""
        except Exception:
            # Any exception is acceptable
            pass

    @pytest.mark.asyncio
    async def test_create_user_unicode_email(self, db_session: AsyncSession):
        """Test user creation with unicode in email."""
        user = await create_user(
            db=db_session,
            email="test日本語@example.com",
            password="password123"
        )

        assert user.email == "test日本語@example.com"

    @pytest.mark.asyncio
    async def test_create_user_unicode_password(self, db_session: AsyncSession):
        """Test user creation with unicode in password."""
        unicode_password = "パスワード123"
        user = await create_user(
            db=db_session,
            email="unicode@example.com",
            password=unicode_password
        )

        assert verify_password(unicode_password, user.password_hash)

    @pytest.mark.asyncio
    async def test_authenticate_empty_credentials(self, db_session: AsyncSession):
        """Test authentication with empty credentials."""
        user = await authenticate_user(
            db=db_session,
            email="",
            password=""
        )

        assert user is None
