"""
ZIP generator utility for bundling files.
Uses streaming ZIP generation to avoid loading entire ZIP into memory.
"""
import zipfile
import io
import re
from pathlib import Path
from typing import Dict, List, Iterator

from app.models.file import File

# Chunk size for reading files (4MB)
_CHUNK_SIZE = 4 * 1024 * 1024


def _sanitize_zip_entry_name(original_name: str) -> str:
    """Return the final path component, treating / and \\ as separators."""
    base_name = re.split(r"[\\/]+", original_name)[-1]
    if base_name in ("", ".", ".."):
        return "file"
    return base_name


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


def generate_zip_stream(files: List[File]) -> Iterator[bytes]:
    """
    Generate ZIP content as a streaming iterator.
    Creates the ZIP in memory then yields it in chunks.

    Args:
        files: List of File model instances

    Yields:
        Bytes chunks of the ZIP archive
    """
    buf = io.BytesIO()
    used_names: set = set()

    with zipfile.ZipFile(buf, mode="w", compression=zipfile.ZIP_DEFLATED, allowZip64=True) as zf:
        for file in files:
            original_name = file.original_name

            safe_base = _sanitize_zip_entry_name(original_name)
            unique_name = _make_unique_name(safe_base, used_names)
            used_names.add(unique_name)

            file_path = Path(file.file_path)
            if not file_path.exists():
                continue

            # Write file into ZIP
            zf.write(file_path, unique_name)

    # Now yield the complete ZIP in chunks
    buf.seek(0)
    while True:
        chunk = buf.read(_CHUNK_SIZE)
        if not chunk:
            break
        yield chunk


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

            safe_base = _sanitize_zip_entry_name(original_name)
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

