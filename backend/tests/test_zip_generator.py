"""
Tests for ZIP generator utility.

Test coverage focuses on:
- Edge cases for duplicate filename handling
- Boundary conditions for filename generation
- ZIP creation with various file scenarios
"""
import pytest
import io
import zipfile
import tempfile
import os
import shutil
from pathlib import Path
from unittest.mock import MagicMock, patch

from app.utils.zip_generator import (
    generate_unique_filename,
    create_zip_from_files,
    get_zip_filename,
)


class TestGenerateUniqueFilename:
    """Test unique filename generation logic."""

    def test_single_unique_filename(self):
        """Test with a single unique filename."""
        filenames = ["document.pdf"]
        result = generate_unique_filename(filenames)

        assert result["document.pdf"] == "document.pdf"

    def test_all_unique_filenames(self):
        """Test with multiple unique filenames."""
        filenames = ["file1.pdf", "file2.pdf", "file3.png"]
        result = generate_unique_filename(filenames)

        assert result["file1.pdf"] == "file1.pdf"
        assert result["file2.pdf"] == "file2.pdf"
        assert result["file3.png"] == "file3.png"

    def test_two_duplicate_filenames(self):
        """Test with exactly 2 duplicate filenames."""
        filenames = ["doc.pdf", "doc.pdf"]
        result = generate_unique_filename(filenames)

        # First occurrence keeps original name
        assert result["doc.pdf"] == "doc.pdf"
        # Second occurrence gets suffix
        assert result["doc.pdf_2"] == "doc_2.pdf"

    def test_three_duplicate_filenames(self):
        """Test with 3 duplicate filenames."""
        filenames = ["report.pdf", "report.pdf", "report.pdf"]
        result = generate_unique_filename(filenames)

        assert result["report.pdf"] == "report.pdf"
        assert result["report.pdf_2"] == "report_2.pdf"
        assert result["report.pdf_3"] == "report_3.pdf"

    def test_multiple_duplicates_of_different_files(self):
        """Test with multiple groups of duplicates."""
        filenames = ["a.pdf", "b.pdf", "a.pdf", "b.pdf", "c.pdf"]
        result = generate_unique_filename(filenames)

        # a.pdf duplicates
        assert result["a.pdf"] == "a.pdf"
        assert result["a.pdf_2"] == "a_2.pdf"
        # b.pdf duplicates
        assert result["b.pdf"] == "b.pdf"
        assert result["b.pdf_2"] == "b_2.pdf"
        # c.pdf unique
        assert result["c.pdf"] == "c.pdf"

    def test_filename_without_extension(self):
        """Test filename without extension."""
        filenames = ["README", "README"]
        result = generate_unique_filename(filenames)

        assert result["README"] == "README"
        assert result["README_2"] == "README_2"  # No extension, suffix appended

    def test_filename_with_multiple_dots(self):
        """Test filename with multiple dots in name."""
        filenames = ["file.backup.old.pdf", "file.backup.old.pdf"]
        result = generate_unique_filename(filenames)

        assert result["file.backup.old.pdf"] == "file.backup.old.pdf"
        # Only last extension is preserved
        assert result["file.backup.old.pdf_2"] == "file.backup.old_2.pdf"

    def test_empty_filename_list(self):
        """Test with empty list."""
        filenames = []
        result = generate_unique_filename(filenames)

        assert result == {}

    def test_special_characters_in_filename(self):
        """Test with special characters in filename."""
        filenames = ["file (1).pdf", "file (1).pdf"]
        result = generate_unique_filename(filenames)

        assert result["file (1).pdf"] == "file (1).pdf"
        assert result["file (1).pdf_2"] == "file (1)_2.pdf"

    def test_japanese_characters_in_filename(self):
        """Test with Japanese characters in filename."""
        filenames = ["テスト.pdf", "テスト.pdf"]
        result = generate_unique_filename(filenames)

        assert result["テスト.pdf"] == "テスト.pdf"
        assert result["テスト.pdf_2"] == "テスト_2.pdf"


class TestCreateZipFromFiles:
    """Test ZIP file creation."""

    @pytest.mark.asyncio
    async def test_create_zip_empty_list(self):
        """Test creating ZIP with no files."""
        zip_buffer = await create_zip_from_files([])

        assert isinstance(zip_buffer, io.BytesIO)
        # Verify it's a valid empty ZIP
        with zipfile.ZipFile(zip_buffer, 'r') as zf:
            assert len(zf.namelist()) == 0

    @pytest.mark.asyncio
    async def test_create_zip_single_file(self):
        """Test creating ZIP with a single file."""
        # Create temp file
        temp_dir = tempfile.mkdtemp()
        temp_file = os.path.join(temp_dir, "test.txt")
        with open(temp_file, "w") as f:
            f.write("Test content")

        try:
            mock_file = MagicMock()
            mock_file.original_name = "test.txt"
            mock_file.file_path = temp_file

            zip_buffer = await create_zip_from_files([mock_file])

            with zipfile.ZipFile(zip_buffer, 'r') as zf:
                assert "test.txt" in zf.namelist()
                assert zf.read("test.txt") == b"Test content"
        finally:
            shutil.rmtree(temp_dir, ignore_errors=True)

    @pytest.mark.asyncio
    async def test_create_zip_multiple_files(self):
        """Test creating ZIP with multiple files."""
        temp_dir = tempfile.mkdtemp()
        files = []

        try:
            for i in range(3):
                temp_file = os.path.join(temp_dir, f"file{i}.txt")
                with open(temp_file, "w") as f:
                    f.write(f"Content {i}")

                mock_file = MagicMock()
                mock_file.original_name = f"file{i}.txt"
                mock_file.file_path = temp_file
                files.append(mock_file)

            zip_buffer = await create_zip_from_files(files)

            with zipfile.ZipFile(zip_buffer, 'r') as zf:
                names = zf.namelist()
                assert "file0.txt" in names
                assert "file1.txt" in names
                assert "file2.txt" in names
        finally:
            shutil.rmtree(temp_dir, ignore_errors=True)

    @pytest.mark.asyncio
    async def test_create_zip_duplicate_filenames(self):
        """Test creating ZIP with duplicate filenames - should be renamed."""
        temp_dir = tempfile.mkdtemp()

        try:
            # Create two different files with same original name
            file1_path = os.path.join(temp_dir, "actual_file1.txt")
            file2_path = os.path.join(temp_dir, "actual_file2.txt")
            with open(file1_path, "w") as f:
                f.write("First file")
            with open(file2_path, "w") as f:
                f.write("Second file")

            mock_file1 = MagicMock()
            mock_file1.original_name = "document.txt"
            mock_file1.file_path = file1_path

            mock_file2 = MagicMock()
            mock_file2.original_name = "document.txt"
            mock_file2.file_path = file2_path

            zip_buffer = await create_zip_from_files([mock_file1, mock_file2])

            with zipfile.ZipFile(zip_buffer, 'r') as zf:
                names = zf.namelist()
                assert "document.txt" in names
                assert "document_2.txt" in names
                assert zf.read("document.txt") == b"First file"
                assert zf.read("document_2.txt") == b"Second file"
        finally:
            shutil.rmtree(temp_dir, ignore_errors=True)

    @pytest.mark.asyncio
    async def test_create_zip_skips_nonexistent_files(self):
        """Test that non-existent files are skipped gracefully."""
        mock_file = MagicMock()
        mock_file.original_name = "missing.txt"
        mock_file.file_path = "/nonexistent/path/missing.txt"

        zip_buffer = await create_zip_from_files([mock_file])

        # Should not raise, just skip
        with zipfile.ZipFile(zip_buffer, 'r') as zf:
            assert len(zf.namelist()) == 0

    @pytest.mark.asyncio
    async def test_create_zip_mixed_existing_and_missing(self):
        """Test ZIP creation with mix of existing and missing files."""
        temp_dir = tempfile.mkdtemp()
        temp_file = os.path.join(temp_dir, "exists.txt")
        with open(temp_file, "w") as f:
            f.write("I exist")

        try:
            mock_existing = MagicMock()
            mock_existing.original_name = "exists.txt"
            mock_existing.file_path = temp_file

            mock_missing = MagicMock()
            mock_missing.original_name = "missing.txt"
            mock_missing.file_path = "/nonexistent/missing.txt"

            zip_buffer = await create_zip_from_files([mock_existing, mock_missing])

            with zipfile.ZipFile(zip_buffer, 'r') as zf:
                names = zf.namelist()
                assert "exists.txt" in names
                assert "missing.txt" not in names
        finally:
            shutil.rmtree(temp_dir, ignore_errors=True)


class TestGetZipFilename:
    """Test ZIP filename generation."""

    def test_basic_filename(self):
        """Test basic filename generation."""
        result = get_zip_filename("MyGacha", "abcdef1234567890")

        assert result == "MyGacha_abcdef12.zip"
        assert result.endswith(".zip")

    def test_sanitizes_special_characters(self):
        """Test that special characters are sanitized."""
        result = get_zip_filename("Test<>:\"/\\|?*Gacha", "token123")

        # Special characters should be replaced with underscore
        assert "<" not in result
        assert ">" not in result
        assert ":" not in result
        assert '"' not in result
        assert "/" not in result
        assert "\\" not in result
        assert "|" not in result
        assert "?" not in result
        assert "*" not in result

    def test_truncates_long_names(self):
        """Test that long names are truncated to 50 characters."""
        long_name = "A" * 100
        result = get_zip_filename(long_name, "token123")

        # Should be truncated: 50 chars + "_" + 8 chars + ".zip"
        safe_part = result.split("_")[0]
        assert len(safe_part) <= 50

    def test_preserves_allowed_characters(self):
        """Test that allowed characters are preserved."""
        result = get_zip_filename("My Gacha-Set_Test", "token123")

        assert " " in result or "_" in result  # Space might be converted
        assert "-" in result
        assert "_" in result

    def test_empty_gacha_name(self):
        """Test with empty gacha name."""
        result = get_zip_filename("", "token123")

        assert result.startswith("_")
        assert result.endswith(".zip")

    def test_japanese_characters_preserved(self):
        """Test that Japanese characters are preserved (as underscores or kept)."""
        result = get_zip_filename("テストガチャ", "token123")

        # Japanese characters will be replaced with underscore since not alphanumeric
        assert result.endswith(".zip")

    def test_token_truncated_to_8_chars(self):
        """Test that only first 8 chars of token are used."""
        result = get_zip_filename("Test", "verylongtoken123456789")

        assert "verylongt" not in result
        assert "verylong" in result


def test_zip_stream_yields_while_writing(tmp_path):
    """ZIP 全体を作ってから流すのではなく、書いた分から出す（メモリに全部を載せない、#387）。"""
    from app.utils.zip_generator import generate_zip_stream

    files = []
    for i in range(3):
        p = tmp_path / f"f{i}.bin"
        p.write_bytes(bytes([i]) * 1000)
        files.append(MagicMock(original_name=p.name, file_path=str(p)))

    chunks = list(generate_zip_stream(files))
    assert len(chunks) >= len(files)
    z = zipfile.ZipFile(io.BytesIO(b"".join(chunks)))
    assert z.namelist() == ["f0.bin", "f1.bin", "f2.bin"]
    assert z.read("f2.bin") == bytes([2]) * 1000


def test_zip_stream_skips_rows_without_a_real_file(tmp_path):
    """パスが空（テキストの行）・無いファイル・フォルダは入れず、流れも止めない。"""
    from app.utils.zip_generator import generate_zip_stream

    real = tmp_path / "real.txt"
    real.write_bytes(b"ok")
    files = [MagicMock(original_name="text", file_path=""), MagicMock(original_name="gone.txt", file_path=str(tmp_path / "gone.txt")),
             MagicMock(original_name="dir", file_path=str(tmp_path)), MagicMock(original_name="real.txt", file_path=str(real))]

    z = zipfile.ZipFile(io.BytesIO(b"".join(generate_zip_stream(files))))
    assert z.namelist() == ["real.txt"]
