import io
import zipfile
from unittest.mock import MagicMock

from app.utils.zip_generator import create_zip_from_files, generate_zip_stream


def _file(tmp_path: object, original_name: str) -> MagicMock:
    file_path = tmp_path / "source"
    file_path.write_bytes(b"example-content")
    file = MagicMock()
    file.original_name = original_name
    file.file_path = str(file_path)
    return file


def test_generate_zip_stream_treats_backslash_as_separator(tmp_path):
    files = [
        _file(tmp_path, "..\\..\\evil.png"),
        _file(tmp_path, "C:\\Users\\x\\a.png"),
    ]

    archive = zipfile.ZipFile(io.BytesIO(b"".join(generate_zip_stream(files))))

    assert archive.namelist() == ["evil.png", "a.png"]


async def test_create_zip_from_files_treats_backslash_as_separator(tmp_path):
    files = [
        _file(tmp_path, "..\\..\\evil.png"),
        _file(tmp_path, "C:\\Users\\x\\a.png"),
    ]

    zip_buffer = await create_zip_from_files(files)

    with zipfile.ZipFile(zip_buffer) as archive:
        assert archive.namelist() == ["evil.png", "a.png"]


def test_generate_zip_stream_uses_file_for_empty_inner_name(tmp_path):
    files = [_file(tmp_path, ""), _file(tmp_path, "/")]

    archive = zipfile.ZipFile(io.BytesIO(b"".join(generate_zip_stream(files))))

    assert archive.namelist() == ["file", "file_2"]


async def test_create_zip_from_files_uses_file_for_empty_inner_name(tmp_path):
    files = [_file(tmp_path, ""), _file(tmp_path, "/")]

    zip_buffer = await create_zip_from_files(files)

    with zipfile.ZipFile(zip_buffer) as archive:
        assert archive.namelist() == ["file", "file_2"]


def test_generate_zip_stream_uses_file_for_dot_inner_name(tmp_path):
    files = [_file(tmp_path, "."), _file(tmp_path, "foo/.")]

    archive = zipfile.ZipFile(io.BytesIO(b"".join(generate_zip_stream(files))))

    assert archive.namelist() == ["file", "file_2"]


async def test_create_zip_from_files_uses_file_for_dot_inner_name(tmp_path):
    files = [_file(tmp_path, "."), _file(tmp_path, "foo/.")]

    zip_buffer = await create_zip_from_files(files)

    with zipfile.ZipFile(zip_buffer) as archive:
        assert archive.namelist() == ["file", "file_2"]


def test_generate_zip_stream_uses_file_for_dot_dot_inner_name(tmp_path):
    files = [_file(tmp_path, ".."), _file(tmp_path, "foo/..")]

    archive = zipfile.ZipFile(io.BytesIO(b"".join(generate_zip_stream(files))))

    assert archive.namelist() == ["file", "file_2"]


async def test_create_zip_from_files_uses_file_for_dot_dot_inner_name(tmp_path):
    files = [_file(tmp_path, ".."), _file(tmp_path, "foo/..")]

    zip_buffer = await create_zip_from_files(files)

    with zipfile.ZipFile(zip_buffer) as archive:
        assert archive.namelist() == ["file", "file_2"]


def test_generate_zip_stream_keeps_ordinary_names(tmp_path):
    files = [_file(tmp_path, "景品A.png"), _file(tmp_path, "a b.zip")]

    archive = zipfile.ZipFile(io.BytesIO(b"".join(generate_zip_stream(files))))

    assert archive.namelist() == ["景品A.png", "a b.zip"]


async def test_create_zip_from_files_numbers_duplicate_ordinary_names(tmp_path):
    files = [_file(tmp_path, "a.png"), _file(tmp_path, "a.png")]

    zip_buffer = await create_zip_from_files(files)

    with zipfile.ZipFile(zip_buffer) as archive:
        assert archive.namelist() == ["a.png", "a_2.png"]
