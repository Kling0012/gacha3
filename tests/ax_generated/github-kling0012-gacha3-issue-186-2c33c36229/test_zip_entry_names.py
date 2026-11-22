import io
import zipfile
from types import SimpleNamespace

import pytest

from app.utils import zip_generator
from app.utils.zip_generator import create_zip_from_files, generate_zip_stream


def _sanitize_zip_entry_name(original_name):
    return zip_generator.sanitize_zip_entry_name(original_name)


def _file(tmp_path, original_name):
    file_path = tmp_path / "source.bin"
    file_path.write_bytes(b"content")
    return SimpleNamespace(original_name=original_name, file_path=str(file_path))


def test_sanitize_keeps_last_component_for_relative_backslashes():
    assert _sanitize_zip_entry_name(r"..\..\evil.png") == "evil.png"


def test_sanitize_keeps_last_component_for_windows_absolute_path():
    assert _sanitize_zip_entry_name(r"C:\Users\x\a.png") == "a.png"


def test_sanitize_replaces_parent_component_with_file():
    assert _sanitize_zip_entry_name("..") == "file"


def test_sanitize_replaces_current_component_with_file():
    assert _sanitize_zip_entry_name(".") == "file"


def test_sanitize_replaces_empty_name_with_file():
    assert _sanitize_zip_entry_name("") == "file"


def test_sanitize_replaces_root_name_with_file():
    assert _sanitize_zip_entry_name("/") == "file"


def test_sanitize_keeps_normal_names():
    assert _sanitize_zip_entry_name("景品A.png") == "景品A.png"
    assert _sanitize_zip_entry_name("a b.zip") == "a b.zip"
    assert _sanitize_zip_entry_name("a.png") == "a.png"


def test_generate_zip_stream_uses_last_component_for_relative_backslashes(tmp_path):
    with zipfile.ZipFile(io.BytesIO(b"".join(generate_zip_stream([_file(tmp_path, r"..\..\evil.png")])))) as archive:
        assert archive.namelist() == ["evil.png"]


@pytest.mark.asyncio
async def test_create_zip_from_files_uses_last_component_for_relative_backslashes(tmp_path):
    archive_buffer = await create_zip_from_files([_file(tmp_path, r"..\..\evil.png")])
    with zipfile.ZipFile(archive_buffer) as archive:
        assert archive.namelist() == ["evil.png"]


def test_generate_zip_stream_suffixes_duplicate_degenerate_names(tmp_path):
    files = [_file(tmp_path, ".."), _file(tmp_path, ".")]
    with zipfile.ZipFile(io.BytesIO(b"".join(generate_zip_stream(files)))) as archive:
        assert archive.namelist() == ["file", "file_2"]


def test_generate_zip_stream_keeps_duplicate_normal_name_behavior(tmp_path):
    files = [_file(tmp_path, "a.png"), _file(tmp_path, "a.png")]
    with zipfile.ZipFile(io.BytesIO(b"".join(generate_zip_stream(files)))) as archive:
        assert archive.namelist() == ["a.png", "a_2.png"]


def test_generate_zip_stream_keeps_normal_names(tmp_path):
    names = ["景品A.png", "a b.zip"]
    files = [_file(tmp_path, name) for name in names]
    with zipfile.ZipFile(io.BytesIO(b"".join(generate_zip_stream(files)))) as archive:
        assert archive.namelist() == names
