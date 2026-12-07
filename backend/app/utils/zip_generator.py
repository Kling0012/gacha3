"""
ZIP generator utility for bundling files.
Uses streaming ZIP generation to avoid loading entire ZIP into memory.
"""
import zipfile
import io
from pathlib import Path
from typing import Dict, List, Iterator

from app.models.file import File

# Chunk size for reading files (4MB)
_CHUNK_SIZE = 4 * 1024 * 1024


def generate_unique_filename(filenames: List[str]) -> Dict[str, str]:
    """
    Generate unique filenames for a list that may contain duplicates.

    Returns a dict mapping lookup_key -> unique_filename:
    - First occurrence: key = original_name, value = original_name
    - N-th duplicate (N >= 2): key = "original_name_N", value = "stem_N.ext"
    """
    result: Dict[str, str] = {}
    name_counts: Dict[str, int] = {}

    for filename in filenames:
        if filename not in name_counts:
            name_counts[filename] = 1
            result[filename] = filename
        else:
            name_counts[filename] += 1
            count = name_counts[filename]
            key = f"{filename}_{count}"
            path = Path(filename)
            if path.suffix:
                unique_name = f"{path.stem}_{count}{path.suffix}"
            else:
                unique_name = f"{filename}_{count}"
            result[key] = unique_name

    return result


def _make_unique_name(original_name: str, used_names: set) -> str:
    """Return a unique filename, appending a counter if needed."""
    if original_name not in used_names:
        return original_name
    path = Path(original_name)
    counter = 2
    while True:
        candidate = f"{path.stem}_{counter}{path.suffix}"
        if candidate not in used_names:
            return candidate
        counter += 1


def sanitize_zip_entry_name(original_name: str) -> str:
    """Return only the final path component for a ZIP entry name."""
    name = Path(original_name.replace("\\", "/")).name
    if name in ("", ".", ".."):
        return "file"
    return name


class _Sink(io.RawIOBase):
    """zipfile が書いた分を溜め、take() で渡して空にする書き込み先（seek できないので zipfile は data descriptor で書く）。"""

    def __init__(self):
        self._buf = bytearray()

    def writable(self) -> bool:
        return True

    def write(self, b) -> int:
        self._buf += b
        return len(b)

    def take(self) -> bytes:
        out = bytes(self._buf)
        self._buf.clear()
        return out


def generate_zip_stream(files: List[File]) -> Iterator[bytes]:
    """
    Generate ZIP content as a streaming iterator.
    ファイルを _CHUNK_SIZE ずつ読んで書いた分から流す（ZIP 全体をメモリに載せない、#387）。

    Args:
        files: List of File model instances

    Yields:
        Bytes chunks of the ZIP archive
    """
    sink = _Sink()
    used_names: set = set()

    with zipfile.ZipFile(sink, mode="w", compression=zipfile.ZIP_DEFLATED, allowZip64=True) as zf:
        for file in files:
            original_name = file.original_name

            safe_base = sanitize_zip_entry_name(original_name)
            unique_name = _make_unique_name(safe_base, used_names)
            used_names.add(unique_name)

            file_path = Path(file.file_path)
            # 実体のファイルだけ（無い物と、パスが空のテキストの行＝「.」のようなフォルダは飛ばす）
            if not file_path.is_file():
                continue

            # Write file into ZIP
            info = zipfile.ZipInfo.from_file(file_path, unique_name)
            info.compress_type = zipfile.ZIP_DEFLATED
            with open(file_path, "rb") as src, zf.open(info, "w") as dest:
                while chunk := src.read(_CHUNK_SIZE):
                    dest.write(chunk)
                    if out := sink.take():
                        yield out
            if out := sink.take():
                yield out
    if out := sink.take():
        yield out


async def create_zip_from_files(files: List[File]) -> io.BytesIO:
    """
    Create a ZIP file from a list of File records (legacy in-memory version).
    Kept for backward compatibility. Prefer generate_zip_stream for large files.

    Args:
        files: List of File model instances

    Returns:
        BytesIO buffer containing the ZIP file
    """
    zip_buffer = io.BytesIO()
    used_names: set = set()

    with zipfile.ZipFile(zip_buffer, "w", zipfile.ZIP_DEFLATED) as zf:
        for file in files:
            original_name = file.original_name

            safe_base = sanitize_zip_entry_name(original_name)
            unique_name = _make_unique_name(safe_base, used_names)
            used_names.add(unique_name)

            file_path = Path(file.file_path)
            if file_path.exists():
                zf.write(file_path, unique_name)

    zip_buffer.seek(0)
    return zip_buffer


def get_zip_filename(gacha_set_name: str, token: str) -> str:
    """Generate a filename for the ZIP download."""
    # Sanitize gacha set name
    safe_name = "".join(c if c.isalnum() or c in (' ', '-', '_') else '_' for c in gacha_set_name)
    safe_name = safe_name[:50]  # Limit length
    return f"{safe_name}_{token[:8]}.zip"

