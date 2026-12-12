"""
Extended feature tests for:
- Real file upload (PDF, image)
- Stock quantity management
- Password reset flow
- Invitation flow
- Site admin features
"""
import pytest
import tempfile
import os
import shutil
from pathlib import Path
from unittest.mock import patch, MagicMock, AsyncMock
from datetime import datetime, timezone, timedelta
from httpx import AsyncClient
from sqlalchemy import select

from app.models.user import User
from app.models.file import File
from app.models.invitation import InvitationToken
from app.models.password_reset import PasswordResetToken
from app.services.file_upload import (
    upload_file,
    create_text_entry,
    update_file_stock,
    get_file_by_id,
    delete_file,
)


# ============== File Upload Tests (Real Files) ==============

class TestFileUploadWithRealFiles:
    """Test file upload with real file data (PDF, image)."""

    @pytest.mark.asyncio
    async def test_upload_pdf_file(self, db_session, test_project, test_user):
        """Test uploading a real PDF file."""
        temp_dir = tempfile.mkdtemp()
        try:
            with patch('app.services.file_upload.settings.UPLOAD_DIR', temp_dir):
                # Simulate a PDF file
                mock_file = MagicMock()
                mock_file.filename = "document.pdf"
                mock_file.content_type = "application/pdf"

                # Minimal PDF content (header)
                pdf_content = b"%PDF-1.4\n%mock pdf content\n%%EOF"

                read_done = [False]
                async def mock_read(size: int = -1):
                    if read_done[0]:
                        return b""
                    read_done[0] = True
                    return pdf_content

                mock_file.read = mock_read

                file_record = await upload_file(
                    db=db_session,
                    project_id=test_project.id,
                    file=mock_file,
                    user_id=test_user.id
                )

                assert file_record is not None
                assert file_record.original_name == "document.pdf"
                assert file_record.file_size == len(pdf_content)
                assert file_record.file_type == "file"
                assert file_record.file_path.endswith(".pdf")
                assert os.path.exists(file_record.file_path)
        finally:
            shutil.rmtree(temp_dir, ignore_errors=True)

    @pytest.mark.asyncio
    async def test_upload_image_file_png(self, db_session, test_project, test_user):
        """Test uploading a real PNG image file."""
        temp_dir = tempfile.mkdtemp()
        try:
            with patch('app.services.file_upload.settings.UPLOAD_DIR', temp_dir):
                mock_file = MagicMock()
                mock_file.filename = "screenshot.png"
                mock_file.content_type = "image/png"

                # Minimal PNG header
                png_content = b"\x89PNG\r\n\x1a\n" + b"x" * 1024

                read_done = [False]
                async def mock_read(size: int = -1):
                    if read_done[0]:
                        return b""
                    read_done[0] = True
                    return png_content

                mock_file.read = mock_read

                file_record = await upload_file(
                    db=db_session,
                    project_id=test_project.id,
                    file=mock_file,
                    user_id=test_user.id
                )

                assert file_record is not None
                assert file_record.original_name == "screenshot.png"
                assert file_record.file_size == len(png_content)
                assert file_record.mime_type == "image/png"
                assert file_record.file_path.endswith(".png")
        finally:
            shutil.rmtree(temp_dir, ignore_errors=True)

    @pytest.mark.asyncio
    async def test_upload_file_preserves_extension(self, db_session, test_project, test_user):
        """Test that uploaded file preserves original extension."""
        temp_dir = tempfile.mkdtemp()
        try:
            with patch('app.services.file_upload.settings.UPLOAD_DIR', temp_dir):
                for ext in ["pdf", "png", "jpg", "zip"]:
                    mock_file = MagicMock()
                    mock_file.filename = f"file.{ext}"
                    mock_file.content_type = "application/octet-stream"

                    read_done = [False]
                    async def mock_read(size: int = -1):
                        if read_done[0]:
                            return b""
                        read_done[0] = True
                        return b"content"

                    mock_file.read = mock_read

                    file_record = await upload_file(
                        db=db_session,
                        project_id=test_project.id,
                        file=mock_file,
                        user_id=test_user.id
                    )
                    assert file_record.file_path.endswith(f".{ext}")
        finally:
            shutil.rmtree(temp_dir, ignore_errors=True)

    @pytest.mark.asyncio
    async def test_upload_rejects_disallowed_extension(self, db_session, test_project, test_user):
        """Test that disallowed file extensions are rejected."""
        from fastapi import HTTPException

        mock_file = MagicMock()
        mock_file.filename = "malicious.exe"
        mock_file.content_type = "application/octet-stream"

        async def mock_read(size: int = -1):
            return b"binary"

        mock_file.read = mock_read

        with pytest.raises(HTTPException) as exc_info:
            await upload_file(
                db=db_session,
                project_id=test_project.id,
                file=mock_file,
                user_id=test_user.id
            )
        assert exc_info.value.status_code == 400
        assert "許可されていない" in exc_info.value.detail or "許可" in exc_info.value.detail


# ============== Stock Quantity Management Tests ==============

class TestStockQuantity:
    """Test stock quantity management for files."""

    @pytest.mark.asyncio
    async def test_create_file_with_finite_stock(self, db_session, test_project, test_user):
        """Test creating a file with finite stock."""
        file_record = File(
            project_id=test_project.id,
            filename="limited.pdf",
            original_name="limited.pdf",
            file_path="/tmp/limited.pdf",
            file_size=1024,
            mime_type="application/pdf",
            uploaded_by=test_user.id,
            file_type="file",
            stock_quantity=5
        )
        db_session.add(file_record)
        await db_session.commit()
        await db_session.refresh(file_record)

        assert file_record.stock_quantity == 5

    @pytest.mark.asyncio
    async def test_create_file_with_unlimited_stock(self, db_session, test_project, test_user):
        """Test creating a file with unlimited stock (NULL)."""
        file_record = File(
            project_id=test_project.id,
            filename="unlimited.pdf",
            original_name="unlimited.pdf",
            file_path="/tmp/unlimited.pdf",
            file_size=1024,
            mime_type="application/pdf",
            uploaded_by=test_user.id,
            file_type="file",
            stock_quantity=None
        )
        db_session.add(file_record)
        await db_session.commit()
        await db_session.refresh(file_record)

        assert file_record.stock_quantity is None

    @pytest.mark.asyncio
    async def test_update_stock_to_zero(self, db_session, test_file):
        """Test updating stock to zero (sold out)."""
        updated = await update_file_stock(
            db=db_session,
            file_id=test_file.id,
            project_id=test_file.project_id,
            stock_quantity=0
        )

        assert updated is not None
        assert updated.stock_quantity == 0

    @pytest.mark.asyncio
    async def test_update_stock_to_unlimited(self, db_session, test_file):
        """Test updating stock to unlimited (NULL)."""
        updated = await update_file_stock(
            db=db_session,
            file_id=test_file.id,
            project_id=test_file.project_id,
            stock_quantity=None
        )

        assert updated is not None
        assert updated.stock_quantity is None

    @pytest.mark.asyncio
    async def test_stock_quantity_negative_rejected_by_constraint(
        self, db_session, test_project, test_user
    ):
        """Test that negative stock quantity is rejected by DB constraint."""
        from sqlalchemy.exc import IntegrityError

        file_record = File(
            project_id=test_project.id,
            filename="neg.pdf",
            original_name="neg.pdf",
            file_path="/tmp/neg.pdf",
            file_size=1024,
            mime_type="application/pdf",
            uploaded_by=test_user.id,
            file_type="file",
            stock_quantity=-1
        )
        db_session.add(file_record)

        with pytest.raises(IntegrityError):
            await db_session.commit()
        await db_session.rollback()

    @pytest.mark.asyncio
    async def test_gacha_decrements_stock_to_zero(
        self, db_session, test_project, test_target
    ):
        """Test that gacha roll decrements stock and detects sold-out state."""
        from app.services.gacha_engine import create_gacha_set, add_gacha_prize, roll_gacha, update_gacha_set_status
        from app.models.gacha import GachaSetStatus, DrawMode

        gacha_set = await create_gacha_set(
            db=db_session,
            project_id=test_project.id,
            name="Stock Roll Test",
            draw_mode=DrawMode.REPEATABLE.value
        )

        file = File(
            project_id=test_project.id,
            filename="sr.pdf",
            original_name="sr.pdf",
            file_path="/tmp/sr.pdf",
            file_size=1024,
            uploaded_by=1,
            stock_quantity=1
        )
        db_session.add(file)
        await db_session.flush()

        await add_gacha_prize(
            db=db_session, gacha_set_id=gacha_set.id,
            name="Limited", weight=100, file_id=file.id
        )
        await update_gacha_set_status(db_session, gacha_set.id, GachaSetStatus.ACTIVE.value)

        # First roll: stock 1 -> 0
        await roll_gacha(
            db=db_session, gacha_set_id=gacha_set.id, target_id=test_target.id, count=1
        )
        await db_session.refresh(file)
        assert file.stock_quantity == 0

    @pytest.mark.asyncio
    async def test_gacha_detects_out_of_stock(
        self, db_session, test_project, test_target
    ):
        """Test that gacha detects when prize is out of stock."""
        from app.services.gacha_engine import create_gacha_set, add_gacha_prize, roll_gacha, update_gacha_set_status
        from app.models.gacha import GachaSetStatus, DrawMode

        gacha_set = await create_gacha_set(
            db=db_session,
            project_id=test_project.id,
            name="Out Of Stock Test",
            draw_mode=DrawMode.REPEATABLE.value
        )

        # Pre-create a sold-out file
        sold_out = File(
            project_id=test_project.id,
            filename="so.pdf",
            original_name="so.pdf",
            file_path="/tmp/so.pdf",
            file_size=1024,
            uploaded_by=1,
            stock_quantity=0
        )
        db_session.add(sold_out)
        await db_session.flush()

        await add_gacha_prize(
            db=db_session, gacha_set_id=gacha_set.id,
            name="SoldOut", weight=100, file_id=sold_out.id, is_lose=False
        )
        # Add a lose prize so something can be selected
        await add_gacha_prize(
            db=db_session, gacha_set_id=gacha_set.id,
            name="Lose", weight=1, is_lose=True, lose_message="Sorry"
        )
        await update_gacha_set_status(db_session, gacha_set.id, GachaSetStatus.ACTIVE.value)

        result = await roll_gacha(
            db=db_session, gacha_set_id=gacha_set.id, target_id=test_target.id, count=1
        )

        # The SoldOut prize should be reported as out of stock
        assert "SoldOut" in result["stock_out_prize_names"]


# ============== Password Reset Flow Tests ==============

class TestPasswordReset:
    """Test password reset flow."""

    @pytest.mark.asyncio
    async def test_request_password_reset_for_existing_user(
        self, client: AsyncClient, test_user: User
    ):
        """Test requesting password reset for an existing user."""
        with patch('app.routers.auth.send_password_reset_email', return_value=True):
            response = await client.post(
                "/api/auth/forgot-password",
                json={"email": test_user.email}
            )
        assert response.status_code == 200
        assert "認証コード" in response.json()["message"] or "送信" in response.json()["message"]

    @pytest.mark.asyncio
    async def test_request_password_reset_for_nonexistent_user(
        self, client: AsyncClient
    ):
        """Test requesting password reset for a non-existent user (should still return 200)."""
        response = await client.post(
            "/api/auth/forgot-password",
            json={"email": "nonexistent@example.com"}
        )
        assert response.status_code == 200  # Prevent email enumeration

    @pytest.mark.asyncio
    async def test_reset_password_with_valid_code(
        self, client: AsyncClient, test_user: User, db_session
    ):
        """Test resetting password with a valid code."""
        # Create a valid reset token directly (bypassing rate-limited forgot-password)
        reset_token = PasswordResetToken(
            token="654321",
            user_id=test_user.id,
            expires_at=datetime.now(timezone.utc) + timedelta(minutes=15)
        )
        db_session.add(reset_token)
        await db_session.commit()

        # Reset password with the code
        response = await client.post(
            "/api/auth/reset-password",
            json={
                "email": test_user.email,
                "code": "654321",
                "new_password": "newpassword123"
            }
        )
        assert response.status_code == 200
        assert "access_token" in response.json()

        # Verify token is now marked as used
        await db_session.refresh(reset_token)
        assert reset_token.used_at is not None

    @pytest.mark.asyncio
    async def test_reset_password_with_invalid_code(
        self, client: AsyncClient, test_user: User
    ):
        """Test resetting password with an invalid code."""
        response = await client.post(
            "/api/auth/reset-password",
            json={
                "email": test_user.email,
                "code": "000000",
                "new_password": "newpassword123"
            }
        )
        assert response.status_code == 400
        assert "無効" in response.json()["detail"]

    @pytest.mark.asyncio
    async def test_reset_password_with_expired_code(
        self, client: AsyncClient, test_user: User, db_session
    ):
        """Test resetting password with an expired code."""
        # Create an expired token directly
        expired_token = PasswordResetToken(
            token="111111",
            user_id=test_user.id,
            expires_at=datetime.now(timezone.utc) - timedelta(minutes=1)
        )
        db_session.add(expired_token)
        await db_session.commit()

        response = await client.post(
            "/api/auth/reset-password",
            json={
                "email": test_user.email,
                "code": "111111",
                "new_password": "newpassword123"
            }
        )
        assert response.status_code == 400

    @pytest.mark.asyncio
    async def test_reset_password_too_short(
        self, client: AsyncClient, test_user: User, db_session
    ):
        """Test resetting password with too short password."""
        # Create a valid reset token directly (bypassing rate-limited forgot-password)
        reset_token = PasswordResetToken(
            token="222222",
            user_id=test_user.id,
            expires_at=datetime.now(timezone.utc) + timedelta(minutes=15)
        )
        db_session.add(reset_token)
        await db_session.commit()

        response = await client.post(
            "/api/auth/reset-password",
            json={
                "email": test_user.email,
                "code": "222222",
                "new_password": "short"  # < 8 chars
            }
        )
        assert response.status_code == 400
        assert "8文字以上" in response.json()["detail"]


# ============== Invitation Flow Tests ==============

class TestInvitationFlow:
    """Test invitation token system."""

    @pytest.mark.asyncio
    async def test_validate_valid_invitation(
        self, client: AsyncClient, invite_token: str
    ):
        """Test validating a valid invitation token."""
        response = await client.get(
            f"/api/auth/invite/validate",
            params={"token": invite_token}
        )
        assert response.status_code == 200
        data = response.json()
        assert data["valid"] is True
        assert data["site_role"] == "normal"

    @pytest.mark.asyncio
    async def test_validate_invalid_invitation(
        self, client: AsyncClient
    ):
        """Test validating an invalid invitation token."""
        response = await client.get(
            f"/api/auth/invite/validate",
            params={"token": "invalid_token_xxxx"}
        )
        assert response.status_code == 200
        data = response.json()
        assert data["valid"] is False

    @pytest.mark.asyncio
    async def test_validate_used_invitation(
        self, client: AsyncClient, db_session, test_user
    ):
        """Test validating an already-used invitation token."""
        used_token = InvitationToken(
            site_role="normal",
            created_by=test_user.id,
            expires_at=datetime.now(timezone.utc) + timedelta(days=1),
            invite_email="used@example.com",
            used_at=datetime.now(timezone.utc)
        )
        db_session.add(used_token)
        await db_session.commit()

        response = await client.get(
            f"/api/auth/invite/validate",
            params={"token": used_token.token}
        )
        assert response.status_code == 200
        data = response.json()
        assert data["valid"] is False
        assert "使用" in data["message"]

    @pytest.mark.asyncio
    async def test_validate_expired_invitation(
        self, client: AsyncClient, db_session, test_user
    ):
        """Test validating an expired invitation token."""
        expired = InvitationToken(
            site_role="normal",
            created_by=test_user.id,
            expires_at=datetime.now(timezone.utc) - timedelta(days=1),
            invite_email="expired@example.com"
        )
        db_session.add(expired)
        await db_session.commit()

        response = await client.get(
            f"/api/auth/invite/validate",
            params={"token": expired.token}
        )
        assert response.status_code == 200
        data = response.json()
        assert data["valid"] is False
        assert "期限" in data["message"]

    @pytest.mark.asyncio
    async def test_register_with_invitation(
        self, client: AsyncClient, invite_token: str
    ):
        """Test registering a new user with an invitation token."""
        response = await client.post(
            "/api/auth/invite/register",
            json={
                "agree_terms": True,
                "token": invite_token,
                "password": "newpassword123",
                "username": "newuser"
            }
        )
        assert response.status_code == 201
        data = response.json()
        assert "access_token" in data
        assert data["user"]["email"] == "newuser@example.com"

    @pytest.mark.asyncio
    async def test_register_with_used_invitation_fails(
        self, client: AsyncClient, db_session, test_user
    ):
        """Test that registering with a used invitation token fails."""
        used = InvitationToken(
            site_role="normal",
            created_by=test_user.id,
            expires_at=datetime.now(timezone.utc) + timedelta(days=1),
            invite_email="another@example.com",
            used_at=datetime.now(timezone.utc)
        )
        db_session.add(used)
        await db_session.commit()

        response = await client.post(
            "/api/auth/invite/register",
            json={
                "agree_terms": True,
                "token": used.token,
                "password": "newpassword123"
            }
        )
        assert response.status_code == 400
        assert "使用" in response.json()["detail"]


# ============== Site Admin Tests ==============

class TestSiteAdmin:
    """Test site admin features."""

    @pytest.mark.asyncio
    async def test_list_users_as_admin(
        self, client: AsyncClient, test_user: User, db_session
    ):
        """Test listing all users via admin endpoint."""
        # Make test_user a super_admin
        test_user.site_role = "super_admin"
        await db_session.commit()
        await db_session.refresh(test_user)

        # The admin user endpoints live at /api/auth/admin/users (cookie auth);
        # their HTTP contract is covered by test_admin_users_cookie.py.
        # Here we verify the service layer underneath.
        from app.services.auth import get_user_by_id
        user = await get_user_by_id(db_session, test_user.id)
        assert user is not None
        assert user.site_role == "super_admin"

    @pytest.mark.asyncio
    async def test_super_admin_role_check(self, db_session, test_user):
        """Test that super_admin role is properly checked."""
        from app.services.auth import get_user_by_id

        # Initially normal
        await db_session.refresh(test_user)
        assert test_user.site_role == "normal"

        # Promote to super_admin
        test_user.site_role = "super_admin"
        await db_session.commit()
        await db_session.refresh(test_user)

        user = await get_user_by_id(db_session, test_user.id)
        assert user.site_role == "super_admin"

    @pytest.mark.asyncio
    async def test_admin_user_can_be_deactivated(
        self, db_session, test_user
    ):
        """Test that admin can deactivate a user."""
        assert test_user.is_active is True

        test_user.is_active = False
        await db_session.commit()
        await db_session.refresh(test_user)

        assert test_user.is_active is False

    @pytest.mark.asyncio
    async def test_deactivated_user_cannot_login(
        self, client: AsyncClient, test_user: User, db_session
    ):
        """Test that a deactivated user cannot login."""
        from fastapi import HTTPException
        from app.services.auth import authenticate_user

        test_user.is_active = False
        await db_session.commit()
        await db_session.refresh(test_user)

        # Service-level: deactivated user should be rejected by authenticate_user
        with pytest.raises(HTTPException) as exc_info:
            await authenticate_user(
                db=db_session,
                email=test_user.email,
                password="password123"
            )
        assert exc_info.value.status_code == 403
        assert "無効化" in exc_info.value.detail

        # Verify is_active is False
        assert test_user.is_active is False

    @pytest.mark.asyncio
    async def test_invite_with_super_admin_role(
        self, client: AsyncClient, db_session, super_admin_user
    ):
        """Test creating a super_admin invitation."""
        from app.routers.auth import get_current_user
        from fastapi import Depends

        # Create super_admin invitation directly via DB
        # 作る人は今もサイト管理者でないと使えない（#494）
        invite = InvitationToken(
            site_role="super_admin",
            created_by=super_admin_user.id,
            expires_at=datetime.now(timezone.utc) + timedelta(days=1),
            invite_email="newadmin@example.com"
        )
        db_session.add(invite)
        await db_session.commit()

        # Validate the invitation
        response = await client.get(
            "/api/auth/invite/validate",
            params={"token": invite.token}
        )
        assert response.status_code == 200
        data = response.json()
        assert data["site_role"] == "super_admin"

        # Register using the invitation
        register_response = await client.post(
            "/api/auth/invite/register",
            json={
                "agree_terms": True,
                "token": invite.token,
                "password": "adminpassword123",
                "username": "newadmin"
            }
        )
        assert register_response.status_code == 201
        new_admin = register_response.json()["user"]
        assert new_admin["site_role"] == "super_admin"
        assert new_admin["email"] == "newadmin@example.com"


# ============== Delete File Tests (Cleanup) ==============

class TestFileDeletion:
    """Test file deletion."""

    @pytest.mark.asyncio
    async def test_delete_existing_file(self, db_session, test_file):
        """Test deleting an existing file."""
        result = await delete_file(
            db=db_session,
            file_id=test_file.id,
            project_id=test_file.project_id
        )
        assert result is True

        # Verify file is gone
        deleted = await get_file_by_id(
            db=db_session,
            file_id=test_file.id,
            project_id=test_file.project_id
        )
        assert deleted is None

    @pytest.mark.asyncio
    async def test_delete_nonexistent_file(self, db_session, test_project):
        """Test deleting a file that doesn't exist."""
        result = await delete_file(
            db=db_session,
            file_id=99999,
            project_id=test_project.id
        )
        assert result is False

    @pytest.mark.asyncio
    async def test_delete_file_wrong_project(self, db_session, test_file, test_other_project):
        """Test that a file cannot be deleted via the wrong project."""
        result = await delete_file(
            db=db_session,
            file_id=test_file.id,
            project_id=test_other_project.id
        )
        assert result is False  # File not found in this project
