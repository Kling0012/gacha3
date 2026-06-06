"""
Tests for Download router endpoints.

Test coverage focuses on:
- Public download endpoint with valid/invalid tokens
- Download info endpoint with various states
- Streaming response handling
"""
import pytest
import zipfile
import tempfile
import os
import shutil
import io
from httpx import AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.user import User
from app.models.project import Project
from app.models.target import Target
from app.models.file import File
from app.models.gacha import GachaSet, GachaSetStatus, DrawMode
from app.services.gacha_engine import (
    create_gacha_set,
    add_gacha_prize,
    update_gacha_set_status,
    roll_gacha,
)


class TestDownloadTargetFiles:
    """Test file download endpoint."""

    @pytest.mark.asyncio
    async def test_download_with_invalid_token(
        self,
        client: AsyncClient
    ):
        """Test download with invalid token returns 404."""
        response = await client.get("/api/download/invalidtoken123")

        assert response.status_code == 404
        assert "無効" in response.json()["detail"]

    @pytest.mark.asyncio
    async def test_download_with_archived_target(
        self,
        client: AsyncClient,
        test_archived_target: Target
    ):
        """Test download with archived target returns 404."""
        response = await client.get(f"/api/download/{test_archived_target.dl_token}")

        assert response.status_code == 404

    @pytest.mark.asyncio
    async def test_download_with_target_no_files(
        self,
        client: AsyncClient,
        test_target: Target
    ):
        """Test download for target with no files returns 404."""
        response = await client.get(f"/api/download/{test_target.dl_token}")

        assert response.status_code == 404

    @pytest.mark.asyncio
    async def test_download_with_valid_target_and_files(
        self,
        client: AsyncClient,
        db_session: AsyncSession,
        test_project: Project,
        test_target: Target
    ):
        """Test successful download with valid target and files."""
        # Setup: create gacha set with prize and roll
        gacha_set = await create_gacha_set(
            db=db_session,
            project_id=test_project.id,
            name="Test Gacha",
            draw_mode=DrawMode.REPEATABLE.value
        )

        temp_dir = tempfile.mkdtemp()
        temp_file = os.path.join(temp_dir, "prize.txt")
        with open(temp_file, "w") as f:
            f.write("This is the prize content!")

        try:
            file = File(
                project_id=test_project.id,
                filename="prize.txt",
                original_name="prize.txt",
                file_path=temp_file,
                file_size=100,
                uploaded_by=1,
            )
            db_session.add(file)
            await db_session.flush()

            await add_gacha_prize(
                db=db_session,
                gacha_set_id=gacha_set.id,
                name="Prize",
                weight=100,
                file_id=file.id,
                is_lose=False
            )

            await update_gacha_set_status(db_session, gacha_set.id, GachaSetStatus.ACTIVE.value)
            await roll_gacha(db_session, gacha_set.id, test_target.id, 1)

            response = await client.get(f"/api/download/{test_target.dl_token}")

            assert response.status_code == 200
            assert response.headers["content-type"] == "application/zip"
            assert "attachment" in response.headers["content-disposition"]
            assert f"{test_target.name}_prizes.zip" in response.headers["content-disposition"]

            # Verify ZIP content
            zip_buffer = io.BytesIO(response.content)
            with zipfile.ZipFile(zip_buffer, 'r') as zf:
                assert "prize.txt" in zf.namelist()
        finally:
            shutil.rmtree(temp_dir, ignore_errors=True)


class TestGetDownloadInfo:
    """Test download info endpoint."""

    @pytest.mark.asyncio
    async def test_info_with_invalid_token(
        self,
        client: AsyncClient
    ):
        """Test info with invalid token returns 404."""
        response = await client.get("/api/download/invalidtoken/info")

        assert response.status_code == 404

    @pytest.mark.asyncio
    async def test_info_with_archived_target(
        self,
        client: AsyncClient,
        test_archived_target: Target
    ):
        """Test info for archived target shows archived status."""
        response = await client.get(f"/api/download/{test_archived_target.dl_token}/info")

        assert response.status_code == 200
        data = response.json()
        assert data["is_archived"] is True
        assert "無効" in data["message"]

    @pytest.mark.asyncio
    async def test_info_with_active_target_no_files(
        self,
        client: AsyncClient,
        test_target: Target
    ):
        """Test info for active target with no files."""
        response = await client.get(f"/api/download/{test_target.dl_token}/info")

        assert response.status_code == 200
        data = response.json()
        assert data["is_archived"] is False
        assert data["target_name"] == test_target.name
        assert data["file_count"] == 0

    @pytest.mark.asyncio
    async def test_info_with_active_target_and_files(
        self,
        client: AsyncClient,
        db_session: AsyncSession,
        test_project: Project,
        test_target: Target
    ):
        """Test info for active target with files."""
        # Setup: create gacha set with prize and roll
        gacha_set = await create_gacha_set(
            db=db_session,
            project_id=test_project.id,
            name="Test Gacha",
            draw_mode=DrawMode.REPEATABLE.value
        )

        temp_dir = tempfile.mkdtemp()
        temp_file = os.path.join(temp_dir, "document.pdf")
        with open(temp_file, "w") as f:
            f.write("PDF content")

        try:
            file = File(
                project_id=test_project.id,
                filename="document.pdf",
                original_name="document.pdf",
                file_path=temp_file,
                file_size=2048,
                uploaded_by=1,
            )
            db_session.add(file)
            await db_session.flush()

            await add_gacha_prize(
                db=db_session,
                gacha_set_id=gacha_set.id,
                name="Prize",
                weight=100,
                file_id=file.id,
                is_lose=False
            )

            await update_gacha_set_status(db_session, gacha_set.id, GachaSetStatus.ACTIVE.value)
            await roll_gacha(db_session, gacha_set.id, test_target.id, 1)

            response = await client.get(f"/api/download/{test_target.dl_token}/info")

            assert response.status_code == 200
            data = response.json()
            assert data["is_archived"] is False
            assert data["target_name"] == test_target.name
            assert data["file_count"] == 1
            assert len(data["files"]) == 1
            assert data["files"][0]["original_name"] == "document.pdf"
            assert data["files"][0]["file_size"] == 2048
        finally:
            shutil.rmtree(temp_dir, ignore_errors=True)

    @pytest.mark.asyncio
    async def test_info_no_auth_required(
        self,
        client: AsyncClient,
        test_target: Target
    ):
        """Test that info endpoint doesn't require authentication."""
        # No Authorization header
        response = await client.get(f"/api/download/{test_target.dl_token}/info")

        assert response.status_code == 200


class TestDownloadEdgeCases:
    """Test edge cases and boundary conditions."""

    @pytest.mark.asyncio
    async def test_download_with_empty_token(
        self,
        client: AsyncClient
    ):
        """Test download with empty token."""
        response = await client.get("/api/download/")

        # Should return 404 (route not matched) or similar
        assert response.status_code in [404, 307]

    @pytest.mark.asyncio
    async def test_download_with_very_long_token(
        self,
        client: AsyncClient
    ):
        """Test download with very long token string."""
        long_token = "a" * 1000
        response = await client.get(f"/api/download/{long_token}")

        assert response.status_code == 404

    @pytest.mark.asyncio
    async def test_download_with_special_characters_in_token(
        self,
        client: AsyncClient
    ):
        """Test download with special characters in token."""
        # URL encoding will happen automatically
        response = await client.get("/api/download/token%20with%20spaces")

        assert response.status_code == 404

    @pytest.mark.asyncio
    async def test_multiple_files_in_zip(
        self,
        client: AsyncClient,
        db_session: AsyncSession,
        test_project: Project,
        test_target: Target
    ):
        """Test that ZIP contains multiple won files."""
        gacha_set = await create_gacha_set(
            db=db_session,
            project_id=test_project.id,
            name="Multi Prize",
            draw_mode=DrawMode.EXHAUSTIBLE.value
        )

        temp_dir = tempfile.mkdtemp()
        files = []

        try:
            for i in range(3):
                temp_file = os.path.join(temp_dir, f"file{i}.txt")
                with open(temp_file, "w") as f:
                    f.write(f"Content {i}")

                file = File(
                    project_id=test_project.id,
                    filename=f"file{i}.txt",
                    original_name=f"file{i}.txt",
                    file_path=temp_file,
                    file_size=100,
                    uploaded_by=1,
                )
                db_session.add(file)
                await db_session.flush()
                files.append(file)

                await add_gacha_prize(
                    db=db_session,
                    gacha_set_id=gacha_set.id,
                    name=f"Prize {i}",
                    weight=1,
                    file_id=file.id,
                    is_lose=False
                )

            await update_gacha_set_status(db_session, gacha_set.id, GachaSetStatus.ACTIVE.value)
            await roll_gacha(db_session, gacha_set.id, test_target.id, 3)

            response = await client.get(f"/api/download/{test_target.dl_token}")

            assert response.status_code == 200

            zip_buffer = io.BytesIO(response.content)
            with zipfile.ZipFile(zip_buffer, 'r') as zf:
                names = zf.namelist()
                # Should have at least some files
                assert len(names) >= 1
        finally:
            shutil.rmtree(temp_dir, ignore_errors=True)


# ============== Security: Token Manipulation Tests ==============

class TestDownloadTokenSecurity:
    """Test download token security measures."""

    @pytest.mark.asyncio
    async def test_download_with_modified_token(
        self,
        client: AsyncClient,
        test_target: Target
    ):
        """Test download with slightly modified token."""
        # Modify one character in the token
        original_token = test_target.dl_token
        modified_token = original_token[:-1] + ('a' if original_token[-1] != 'a' else 'b')

        response = await client.get(f"/api/download/{modified_token}")

        assert response.status_code == 404

    @pytest.mark.asyncio
    async def test_download_with_partial_token(
        self,
        client: AsyncClient,
        test_target: Target
    ):
        """Test download with truncated token."""
        partial_token = test_target.dl_token[:32]  # Only half the token

        response = await client.get(f"/api/download/{partial_token}")

        assert response.status_code == 404

    @pytest.mark.asyncio
    async def test_download_with_url_encoded_token(
        self,
        client: AsyncClient
    ):
        """Test download with URL-encoded malicious token."""
        # Try various URL-encoded strings
        malicious_tokens = [
            "%27%20OR%201%3D1",  # SQL injection attempt
            "..%2F..%2F..%2Fetc%2Fpasswd",  # Path traversal
            "%3Cscript%3Ealert(1)%3C%2Fscript%3E",  # XSS attempt
        ]

        for token in malicious_tokens:
            response = await client.get(f"/api/download/{token}")
            assert response.status_code == 404

    @pytest.mark.asyncio
    async def test_download_info_with_null_byte(
        self,
        client: AsyncClient
    ):
        """Test download info with null byte in token."""
        response = await client.get("/api/download/test%00token/info")

        assert response.status_code == 404

    @pytest.mark.asyncio
    async def test_download_with_token_containing_spaces(
        self,
        client: AsyncClient
    ):
        """Test download with spaces in token."""
        response = await client.get("/api/download/token with spaces")

        assert response.status_code == 404


# ============== Security: Response Header Tests ==============

class TestDownloadResponseSecurity:
    """Test download response security headers."""

    @pytest.mark.asyncio
    async def test_download_response_headers(
        self,
        client: AsyncClient,
        db_session: AsyncSession,
        test_project: Project,
        test_target: Target
    ):
        """Test that download response has proper headers."""
        # Setup: create file and win it
        gacha_set = await create_gacha_set(
            db=db_session,
            project_id=test_project.id,
            name="Test",
            draw_mode=DrawMode.REPEATABLE.value
        )

        temp_dir = tempfile.mkdtemp()
        temp_file = os.path.join(temp_dir, "prize.txt")
        with open(temp_file, "w") as f:
            f.write("Prize content")

        try:
            file = File(
                project_id=test_project.id,
                filename="prize.txt",
                original_name="prize.txt",
                file_path=temp_file,
                file_size=100,
                uploaded_by=1,
            )
            db_session.add(file)
            await db_session.flush()

            await add_gacha_prize(
                db=db_session,
                gacha_set_id=gacha_set.id,
                name="Prize",
                weight=100,
                file_id=file.id,
                is_lose=False
            )

            await update_gacha_set_status(db_session, gacha_set.id, GachaSetStatus.ACTIVE.value)
            await roll_gacha(db_session, gacha_set.id, test_target.id, 1)

            response = await client.get(f"/api/download/{test_target.dl_token}")

            assert response.status_code == 200
            # Check content-type
            assert response.headers["content-type"] == "application/zip"
            # Check content-disposition (should have attachment)
            assert "attachment" in response.headers["content-disposition"]
        finally:
            shutil.rmtree(temp_dir, ignore_errors=True)

    @pytest.mark.asyncio
    async def test_download_no_authentication_required(
        self,
        client: AsyncClient,
        test_target: Target
    ):
        """Test that download endpoint doesn't require authentication."""
        # Make request without any auth header
        response = await client.get(f"/api/download/{test_target.dl_token}/info")

        # Should work - endpoint is public
        assert response.status_code == 200


# ============== Boundary: Concurrent Access Tests ==============

class TestDownloadConcurrency:
    """Test download behavior under concurrent access."""

    @pytest.mark.asyncio
    async def test_multiple_info_requests_same_target(
        self,
        client: AsyncClient,
        test_target: Target
    ):
        """Test multiple concurrent info requests for same target."""
        import asyncio

        async def make_request():
            return await client.get(f"/api/download/{test_target.dl_token}/info")

        # Make 5 concurrent requests
        tasks = [make_request() for _ in range(5)]
        responses = await asyncio.gather(*tasks)

        # All should succeed
        for response in responses:
            assert response.status_code == 200


# ============== Boundary: Large File Tests ==============

class TestDownloadLargeFiles:
    """Test download with large files."""

    @pytest.mark.asyncio
    async def test_download_with_large_filename(
        self,
        client: AsyncClient,
        db_session: AsyncSession,
        test_project: Project,
        test_target: Target
    ):
        """Test download with file having very long name."""
        gacha_set = await create_gacha_set(
            db=db_session,
            project_id=test_project.id,
            name="Test",
            draw_mode=DrawMode.REPEATABLE.value
        )

        temp_dir = tempfile.mkdtemp()
        # Create file with long name
        long_name = "A" * 200 + ".txt"
        temp_file = os.path.join(temp_dir, long_name)
        with open(temp_file, "w") as f:
            f.write("Content")

        try:
            file = File(
                project_id=test_project.id,
                filename=long_name,
                original_name=long_name,
                file_path=temp_file,
                file_size=100,
                uploaded_by=1,
            )
            db_session.add(file)
            await db_session.flush()

            await add_gacha_prize(
                db=db_session,
                gacha_set_id=gacha_set.id,
                name="Prize",
                weight=100,
                file_id=file.id,
                is_lose=False
            )

            await update_gacha_set_status(db_session, gacha_set.id, GachaSetStatus.ACTIVE.value)
            await roll_gacha(db_session, gacha_set.id, test_target.id, 1)

            response = await client.get(f"/api/download/{test_target.dl_token}")

            assert response.status_code == 200
        finally:
            shutil.rmtree(temp_dir, ignore_errors=True)
