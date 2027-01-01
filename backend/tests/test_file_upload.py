"""
Tests for file upload service.
"""
import pytest
import tempfile
import os
import shutil
from pathlib import Path
from unittest.mock import AsyncMock, patch, MagicMock

from app.services.file_upload import (
    get_upload_path,
    generate_filename,
    validate_file,
    upload_file,
    create_text_entry,
    get_project_files,
    get_file_by_id,
    delete_file,
    get_files_by_ids,
    update_file_stock,
)
from app.models.file import File


class TestFileUploadUtilities:
    """Test file upload utility functions."""

    def test_get_upload_path(self):
        """Test getting upload path for a project."""
        path = get_upload_path(1)
        assert "projects" in str(path)
        assert "1" in str(path)
        # Cleanup
        if path.exists():
            shutil.rmtree(path.parent, ignore_errors=True)

    def test_generate_filename(self):
        """Test unique filename generation."""
        filename1 = generate_filename("test.pdf")
        filename2 = generate_filename("test.pdf")

        assert filename1 != filename2
        assert filename1.endswith(".pdf")
        assert filename2.endswith(".pdf")

    def test_generate_filename_no_extension(self):
        """Test filename generation without extension."""
        filename = generate_filename("README")
        assert len(filename) > 0

    def test_validate_file_success(self):
        """Test successful file validation."""
        mock_file = MagicMock()
        mock_file.filename = "test.pdf"

        # Should not raise
        validate_file(mock_file)

    def test_validate_file_no_filename(self):
        """Test validation with no filename."""
        mock_file = MagicMock()
        mock_file.filename = None

        from fastapi import HTTPException
        with pytest.raises(HTTPException) as exc_info:
            validate_file(mock_file)
        assert exc_info.value.status_code == 400
        assert "ファイル名" in exc_info.value.detail

    def test_validate_file_invalid_extension(self):
        """Test validation with invalid extension."""
        mock_file = MagicMock()
        mock_file.filename = "test.exe"

        from fastapi import HTTPException
        with pytest.raises(HTTPException) as exc_info:
            validate_file(mock_file)
        assert exc_info.value.status_code == 400
        assert "許可されていない" in exc_info.value.detail


class TestFileUploadOperations:
    """Test file upload operations."""

    @pytest.mark.asyncio
    async def test_upload_file_success(self, db_session, test_project, test_user):
        """Test successful file upload."""
        # Create temp upload directory
        temp_dir = tempfile.mkdtemp()

        try:
            with patch('app.services.file_upload.settings.UPLOAD_DIR', temp_dir):
                mock_file = MagicMock()
                mock_file.filename = "test_upload.pdf"
                mock_file.content_type = "application/pdf"

                read_count = [0]

                async def mock_read(size: int = -1):
                    if read_count[0] == 0:
                        read_count[0] += 1
                        return b"Test content for upload"
                    return b""

                mock_file.read = mock_read

                file_record = await upload_file(
                    db=db_session,
                    project_id=test_project.id,
                    file=mock_file,
                    user_id=test_user.id
                )

                assert file_record is not None
                assert file_record.project_id == test_project.id
                assert file_record.original_name == "test_upload.pdf"
                expected_size = len(b"Test content for upload")
                assert file_record.file_size == expected_size
                assert file_record.stock_quantity is None
                assert os.path.exists(file_record.file_path)
        finally:
            # Cleanup
            shutil.rmtree(temp_dir, ignore_errors=True)

    @pytest.mark.asyncio
    async def test_upload_file_with_stock_success(self, db_session, test_project, test_user):
        """Test successful file upload with finite stock."""
        temp_dir = tempfile.mkdtemp()

        try:
            with patch('app.services.file_upload.settings.UPLOAD_DIR', temp_dir):
                mock_file = MagicMock()
                mock_file.filename = "test_upload.pdf"
                mock_file.content_type = "application/pdf"

                read_count = [0]
                async def mock_read(size: int = -1):
                    if read_count[0] == 0:
                        read_count[0] += 1
                        return b"Test content for upload"
                    return b""

                mock_file.read = mock_read

                file_record = await upload_file(
                    db=db_session,
                    project_id=test_project.id,
                    file=mock_file,
                    user_id=test_user.id,
                    stock_quantity=4,
                )

                assert file_record.stock_quantity == 4
        finally:
            shutil.rmtree(temp_dir, ignore_errors=True)

    @pytest.mark.asyncio
    async def test_upload_file_too_large(self, db_session, test_project, test_user):
        """Test oversized upload is rejected mid-stream and leaves no partial file."""
        temp_dir = tempfile.mkdtemp()

        try:
            with patch('app.services.file_upload.settings.UPLOAD_DIR', temp_dir):
                mock_file = MagicMock()
                mock_file.filename = "large.pdf"
                mock_file.content_type = "application/pdf"

                read_count = [0]

                async def mock_read(size: int = -1):
                    # Single 200MB chunk: bigger than the 100MB limit.
                    if read_count[0] == 0:
                        read_count[0] += 1
                        return b"x" * 200000000
                    return b""

                mock_file.read = mock_read

                from fastapi import HTTPException
                with pytest.raises(HTTPException) as exc_info:
                    await upload_file(
                        db=db_session,
                        project_id=test_project.id,
                        file=mock_file,
                        user_id=test_user.id
                    )
                assert exc_info.value.status_code == 413
                # 中途ファイルは残らない
                leftovers = list(Path(temp_dir).glob("projects/*/*"))
                assert leftovers == []
        finally:
            shutil.rmtree(temp_dir, ignore_errors=True)

    @pytest.mark.asyncio
    async def test_upload_file_multichunk_stream(self, db_session, test_project, test_user):
        """Test multi-chunk streaming upload assembles the exact file content and size."""
        temp_dir = tempfile.mkdtemp()
        chunks = [b"a" * 1024 * 1024, b"b" * 512 * 1024, b"tail"]

        try:
            with patch('app.services.file_upload.settings.UPLOAD_DIR', temp_dir):
                mock_file = MagicMock()
                mock_file.filename = "multi.pdf"
                mock_file.content_type = "application/octet-stream"

                async def mock_read(size: int = -1):
                    return chunks.pop(0) if chunks else b""

                mock_file.read = mock_read

                file_record = await upload_file(
                    db=db_session,
                    project_id=test_project.id,
                    file=mock_file,
                    user_id=test_user.id
                )

                expected = b"".join([b"a" * 1024 * 1024, b"b" * 512 * 1024, b"tail"])
                assert file_record.file_size == len(expected)
                with open(file_record.file_path, "rb") as f:
                    assert f.read() == expected
        finally:
            shutil.rmtree(temp_dir, ignore_errors=True)

    @pytest.mark.asyncio
    async def test_get_project_files(self, db_session, test_project, test_file):
        """Test getting project files."""
        files, total, summary = await get_project_files(db_session, test_project.id)

        assert total >= 1
        assert summary["total_files"] >= 1
        assert any(f.id == test_file.id for f in files)

    @pytest.mark.asyncio
    async def test_get_project_files_empty(self, db_session):
        """Test getting files for project with no files."""
        files, total, summary = await get_project_files(db_session, 9999)

        assert files == []
        assert total == 0
        assert summary["total_files"] == 0

    @pytest.mark.asyncio
    async def test_create_text_entry_with_stock(self, db_session, test_project, test_user):
        """Test creating a text entry with finite stock."""
        file_record = await create_text_entry(
            db=db_session,
            project_id=test_project.id,
            label="Drive Link",
            content="https://example.com/file",
            user_id=test_user.id,
            stock_quantity=2,
        )

        assert file_record.file_type == "text"
        assert file_record.stock_quantity == 2

    @pytest.mark.asyncio
    async def test_get_file_by_id(self, db_session, test_file):
        """Test getting file by ID."""
        file = await get_file_by_id(db_session, test_file.id)

        assert file is not None
        assert file.id == test_file.id

    @pytest.mark.asyncio
    async def test_get_file_by_id_with_project(self, db_session, test_project, test_file):
        """Test getting file by ID with project filter."""
        file = await get_file_by_id(db_session, test_file.id, test_project.id)

        assert file is not None
        assert file.id == test_file.id

    @pytest.mark.asyncio
    async def test_get_file_by_id_wrong_project(self, db_session, test_file):
        """Test getting file by ID with wrong project."""
        file = await get_file_by_id(db_session, test_file.id, 9999)

        assert file is None

    @pytest.mark.asyncio
    async def test_get_file_by_id_not_found(self, db_session):
        """Test getting non-existent file."""
        file = await get_file_by_id(db_session, 9999)

        assert file is None

    @pytest.mark.asyncio
    async def test_delete_file_success(self, db_session, test_project, test_user):
        """Test successful file deletion."""
        # Create a temp file to delete
        temp_dir = tempfile.mkdtemp()
        temp_file_path = os.path.join(temp_dir, "test_delete.txt")
        with open(temp_file_path, "w") as f:
            f.write("test")

        # Create file record
        file_record = File(
            project_id=test_project.id,
            filename="test_delete.txt",
            original_name="test_delete.txt",
            file_path=temp_file_path,
            file_size=4,
            mime_type="text/plain",
            uploaded_by=test_user.id
        )
        db_session.add(file_record)
        await db_session.commit()
        await db_session.refresh(file_record)

        # Delete
        result = await delete_file(db_session, file_record.id, test_project.id)

        assert result is True
        assert not os.path.exists(temp_file_path)

        # Cleanup
        shutil.rmtree(temp_dir, ignore_errors=True)

    @pytest.mark.asyncio
    async def test_delete_file_not_found(self, db_session, test_project):
        """Test deleting non-existent file."""
        result = await delete_file(db_session, 9999, test_project.id)

        assert result is False

    @pytest.mark.asyncio
    async def test_delete_file_removes_it_from_target_common_files(
        self, db_session, test_project, test_user
    ):
        """削除したファイルを共通ファイル参照から外す（DLページの静かな欠落防止）"""
        import secrets
        from app.models.target import Target

        temp_dir = tempfile.mkdtemp()
        temp_file_path = os.path.join(temp_dir, "common_delete.txt")
        with open(temp_file_path, "w") as f:
            f.write("bye")
        file_record = File(
            project_id=test_project.id,
            filename="common_delete.txt",
            original_name="common_delete.txt",
            file_path=temp_file_path,
            file_size=3,
            mime_type="text/plain",
            uploaded_by=test_user.id,
        )
        db_session.add(file_record)
        await db_session.flush()

        target = Target(
            project_id=test_project.id,
            name="CommonFileHolder",
            dl_token=secrets.token_hex(32),
            common_files=[file_record.id, 888],
        )
        db_session.add(target)
        await db_session.commit()
        await db_session.refresh(target)

        result = await delete_file(db_session, file_record.id, test_project.id)

        assert result is True
        await db_session.refresh(target)
        assert file_record.id not in (target.common_files or [])
        # 削除対象外の参照はそのまま残る
        assert 888 in (target.common_files or [])

        shutil.rmtree(temp_dir, ignore_errors=True)

    @pytest.mark.asyncio
    async def test_update_file_stock(self, db_session, test_project, test_file):
        """Test updating file stock."""
        updated = await update_file_stock(
            db_session,
            test_file.id,
            test_project.id,
            6,
        )

        assert updated is not None
        assert updated.stock_quantity == 6

        updated = await update_file_stock(
            db_session,
            test_file.id,
            test_project.id,
            None,
        )

        assert updated is not None
        assert updated.stock_quantity is None

    @pytest.mark.asyncio
    async def test_get_files_by_ids(self, db_session, test_file):
        """Test getting multiple files by IDs."""
        files = await get_files_by_ids(db_session, [test_file.id])

        assert len(files) == 1
        assert files[0].id == test_file.id

    @pytest.mark.asyncio
    async def test_get_files_by_ids_with_project(self, db_session, test_project, test_file):
        """Test getting multiple files by IDs with project filter."""
        files = await get_files_by_ids(db_session, [test_file.id], test_project.id)

        assert len(files) == 1

    @pytest.mark.asyncio
    async def test_get_files_by_ids_empty_list(self, db_session):
        """Test getting files with empty ID list."""
        files = await get_files_by_ids(db_session, [])

        assert files == []

    @pytest.mark.asyncio
    async def test_get_project_files_picker_options_and_query_count(
        self, db_session, test_project, test_user
    ):
        """Test exclude_ids, skipping summary query, and deferring text_content while keeping search."""
        from sqlalchemy import event

        f1 = File(
            project_id=test_project.id,
            owner_id=test_user.id,
            filename="a.stored",
            original_name="Alpha.png",
            file_path="/tmp/a",
            file_size=100,
            mime_type="image/png",
            uploaded_by=test_user.id,
            file_type="file",
        )
        f2 = File(
            project_id=test_project.id,
            owner_id=test_user.id,
            filename="b.stored",
            original_name="Secret Note",
            file_path="",
            file_size=0,
            mime_type="text/plain",
            uploaded_by=test_user.id,
            file_type="text",
            text_content="hidden-search-key-" + ("x" * 2048),
        )
        db_session.add_all([f1, f2])
        await db_session.commit()
        await db_session.refresh(f1)
        await db_session.refresh(f2)
        project_id = test_project.id
        f1_id, f2_id = f1.id, f2.id
        db_session.expire_all()

        sync_engine = db_session.get_bind()
        statements: list[str] = []

        def _capture(_conn, _cursor, statement, _params, _context, _executemany):
            statements.append(statement)

        event.listen(sync_engine, "before_cursor_execute", _capture)
        try:
            # Default: 3 queries (count, summary, select)
            statements.clear()
            items_default, total_default, summary_default = await get_project_files(
                db_session, project_id
            )
            assert total_default == 2
            assert len(items_default) == 2
            assert summary_default is not None
            assert summary_default["total_files"] == 2
            assert len(statements) == 3

            # Picker mode: 2 queries (count, select), summary is None, text_content deferred in SELECT
            db_session.expire_all()
            statements.clear()
            items_picker, total_picker, summary_picker = await get_project_files(
                db_session,
                project_id,
                search="hidden-search-key",
                exclude_ids=[f1_id],
                include_summary=False,
                include_text_content=False,
            )
            assert total_picker == 1
            assert [f.id for f in items_picker] == [f2_id]
            assert summary_picker is None
            assert len(statements) == 2
            select_sql = statements[-1]
            # SELECT list omits files.text_content, while WHERE clause still filters on it
            select_clause = select_sql.split("FROM")[0]
            assert "text_content" not in select_clause
            assert "text_content" in select_sql.split("FROM", 1)[1]
        finally:
            event.remove(sync_engine, "before_cursor_execute", _capture)

