"""
Tests for Download service.

Test coverage focuses on:
- Target lookup by download token
- File retrieval for targets
- Download preparation with various scenarios
- Distribution management
"""
import pytest
import tempfile
import os
import shutil
from datetime import datetime, timezone
from sqlalchemy.ext.asyncio import AsyncSession
from unittest.mock import patch, AsyncMock

from app.models.user import User
from app.models.project import Project
from app.models.target import Target
from app.models.file import File
from app.models.gacha import GachaSet, GachaPrize, GachaRoll, GachaSetStatus, DrawMode
from app.models.distribution import Distribution
from app.services.download import (
    get_target_by_dl_token,
    get_distribution_by_target,
    get_files_for_target,
    mark_distribution_downloaded,
    prepare_target_download,
)
from app.services.gacha_engine import (
    create_gacha_set,
    add_gacha_prize,
    update_gacha_set_status,
    roll_gacha,
    sync_target_distribution,
)


class TestGetTargetByDlToken:
    """Test target lookup by download token."""

    @pytest.mark.asyncio
    async def test_find_target_by_valid_token(
        self,
        db_session: AsyncSession,
        test_target: Target
    ):
        """Test finding target with valid token."""
        result = await get_target_by_dl_token(db_session, test_target.dl_token)

        assert result is not None
        assert result.id == test_target.id
        assert result.dl_token == test_target.dl_token

    @pytest.mark.asyncio
    async def test_returns_none_for_invalid_token(
        self,
        db_session: AsyncSession
    ):
        """Test that invalid token returns None."""
        result = await get_target_by_dl_token(db_session, "invalidtoken123")

        assert result is None

    @pytest.mark.asyncio
    async def test_returns_none_for_empty_token(
        self,
        db_session: AsyncSession
    ):
        """Test that empty token returns None."""
        result = await get_target_by_dl_token(db_session, "")

        assert result is None

    @pytest.mark.asyncio
    async def test_returns_archived_target(
        self,
        db_session: AsyncSession,
        test_archived_target: Target
    ):
        """Test that archived target can still be found (filtering is done by caller)."""
        result = await get_target_by_dl_token(db_session, test_archived_target.dl_token)

        # Function returns the target; caller decides what to do with archived
        assert result is not None
        assert result.is_archived is True


class TestGetDistributionByTarget:
    """Test distribution retrieval."""

    @pytest.mark.asyncio
    async def test_find_existing_distribution(
        self,
        db_session: AsyncSession,
        test_distribution: Distribution
    ):
        """Test finding an existing distribution."""
        result = await get_distribution_by_target(
            db_session,
            test_distribution.target_id,
            test_distribution.project_id
        )

        assert result is not None
        assert result.id == test_distribution.id

    @pytest.mark.asyncio
    async def test_returns_none_for_nonexistent_distribution(
        self,
        db_session: AsyncSession,
        test_target: Target,
        test_project: Project
    ):
        """Test that nonexistent distribution returns None."""
        result = await get_distribution_by_target(
            db_session,
            test_target.id,
            test_project.id
        )

        assert result is None

    @pytest.mark.asyncio
    async def test_wrong_project_returns_none(
        self,
        db_session: AsyncSession,
        test_distribution: Distribution
    ):
        """Test that wrong project ID returns None."""
        result = await get_distribution_by_target(
            db_session,
            test_distribution.target_id,
            9999  # Wrong project ID
        )

        assert result is None


class TestGetFilesForTarget:
    """Test file retrieval for targets."""

    @pytest.mark.asyncio
    async def test_returns_empty_for_target_without_rolls(
        self,
        db_session: AsyncSession,
        test_target: Target
    ):
        """Test that target with no rolls returns empty list."""
        result = await get_files_for_target(db_session, test_target.id)

        assert result == []

    @pytest.mark.asyncio
    async def test_returns_empty_for_target_with_only_loses(
        self,
        db_session: AsyncSession,
        test_project: Project,
        test_target: Target
    ):
        """Test that target with only lose rolls returns empty list."""
        # Create gacha set with only lose prize
        gacha_set = await create_gacha_set(
            db=db_session,
            project_id=test_project.id,
            name="All Lose",
            draw_mode=DrawMode.REPEATABLE.value
        )

        # Add lose prize
        await add_gacha_prize(
            db=db_session,
            gacha_set_id=gacha_set.id,
            name="Lose",
            weight=100,
            is_lose=True,
            lose_message="残念！"
        )

        await update_gacha_set_status(db_session, gacha_set.id, GachaSetStatus.ACTIVE.value)

        # Roll (all should be loses)
        await roll_gacha(db_session, gacha_set.id, test_target.id, 3)

        result = await get_files_for_target(db_session, test_target.id)

        assert result == []

    @pytest.mark.asyncio
    async def test_returns_files_for_target_with_wins(
        self,
        db_session: AsyncSession,
        test_project: Project,
        test_target: Target
    ):
        """Test that target with wins returns files."""
        # Create gacha set with 100% win
        gacha_set = await create_gacha_set(
            db=db_session,
            project_id=test_project.id,
            name="All Win",
            draw_mode=DrawMode.REPEATABLE.value
        )

        # Create temp file
        temp_dir = tempfile.mkdtemp()
        temp_file = os.path.join(temp_dir, "prize.pdf")
        with open(temp_file, "w") as f:
            f.write("Prize content")

        try:
            file = File(
                project_id=test_project.id,
                filename="prize.pdf",
                original_name="prize.pdf",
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

            # Roll and win
            await roll_gacha(db_session, gacha_set.id, test_target.id, 1)

            result = await get_files_for_target(db_session, test_target.id)

            assert len(result) == 1
            assert result[0].original_name == "prize.pdf"
        finally:
            shutil.rmtree(temp_dir, ignore_errors=True)

    @pytest.mark.asyncio
    async def test_returns_unique_files_only(
        self,
        db_session: AsyncSession,
        test_project: Project,
        test_target: Target
    ):
        """Test that duplicate file wins return only unique files."""
        gacha_set = await create_gacha_set(
            db=db_session,
            project_id=test_project.id,
            name="Repeat",
            draw_mode=DrawMode.REPEATABLE.value
        )

        temp_dir = tempfile.mkdtemp()
        temp_file = os.path.join(temp_dir, "prize.pdf")
        with open(temp_file, "w") as f:
            f.write("Prize")

        try:
            file = File(
                project_id=test_project.id,
                filename="prize.pdf",
                original_name="prize.pdf",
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

            # Roll multiple times and win same file
            await roll_gacha(db_session, gacha_set.id, test_target.id, 5)

            result = await get_files_for_target(db_session, test_target.id)

            # Should still be only 1 unique file
            assert len(result) == 1
        finally:
            shutil.rmtree(temp_dir, ignore_errors=True)


class TestMarkDistributionDownloaded:
    """Test distribution download marking."""

    @pytest.mark.asyncio
    async def test_marks_as_downloaded(
        self,
        db_session: AsyncSession,
        test_distribution: Distribution
    ):
        """Test that distribution is marked as downloaded."""
        assert test_distribution.is_downloaded is False
        assert test_distribution.downloaded_at is None

        await mark_distribution_downloaded(db_session, test_distribution)

        await db_session.refresh(test_distribution)
        assert test_distribution.is_downloaded is True
        assert test_distribution.downloaded_at is not None

    @pytest.mark.asyncio
    async def test_downloaded_at_is_utc(
        self,
        db_session: AsyncSession,
        test_distribution: Distribution
    ):
        """Test that downloaded_at timestamp is set correctly."""
        before = datetime.now(timezone.utc)

        await mark_distribution_downloaded(db_session, test_distribution)

        await db_session.refresh(test_distribution)
        # Database may return naive datetime, so compare only if timezone-aware
        # or make both comparable
        downloaded_at = test_distribution.downloaded_at
        assert downloaded_at is not None
        # If timezone-aware, compare directly; otherwise just verify it was set
        if downloaded_at.tzinfo is not None:
            assert downloaded_at >= before
        else:
            # Naive datetime - just verify it's recent (within 1 minute)
            from datetime import timedelta
            assert (datetime.now(timezone.utc).replace(tzinfo=None) - downloaded_at) < timedelta(minutes=1)


class TestPrepareTargetDownload:
    """Test download preparation."""

    @pytest.mark.asyncio
    async def test_returns_none_for_invalid_token(
        self,
        db_session: AsyncSession
    ):
        """Test that invalid token returns None."""
        result = await prepare_target_download(db_session, "invalidtoken")

        assert result is None

    @pytest.mark.asyncio
    async def test_returns_none_for_archived_target(
        self,
        db_session: AsyncSession,
        test_archived_target: Target
    ):
        """Test that archived target returns None."""
        result = await prepare_target_download(db_session, test_archived_target.dl_token)

        assert result is None

    @pytest.mark.asyncio
    async def test_returns_none_for_target_without_files(
        self,
        db_session: AsyncSession,
        test_target: Target
    ):
        """Test that target without any files returns None."""
        result = await prepare_target_download(db_session, test_target.dl_token)

        assert result is None

    @pytest.mark.asyncio
    async def test_returns_zip_for_valid_target_with_files(
        self,
        db_session: AsyncSession,
        test_project: Project,
        test_target: Target
    ):
        """Test successful download preparation."""
        import io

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

            result = await prepare_target_download(db_session, test_target.dl_token)

            assert result is not None
            assert result["zip_stream"] is not None  # streaming iterator
            assert result["filename"] == f"{test_target.name}_prizes.zip"
            assert result["target"].id == test_target.id
        finally:
            shutil.rmtree(temp_dir, ignore_errors=True)
