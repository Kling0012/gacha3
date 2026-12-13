"""アップロードの検証と後片付けの受け入れ試験（issue #436）。

- stock_quantity に負の値を送ると 422 で拒み、イベントのアップロード置き場に何も残さない。
- create_file_record の DB commit が失敗しても、書きかけたファイルを残さない。
- 長すぎるファイル名・Content-Type・ラベルを 400/422 で拒む。
"""
from pathlib import Path
from unittest.mock import AsyncMock

import pytest
from fastapi import HTTPException

from app.config import settings
from app.services.file_upload import upload_file, validate_file_name_and_type


class _FakeUpload:
    """テスト用の小さなアップロードファイル。"""

    def __init__(
        self,
        filename: str = "example.png",
        content_type: str = "image/png",
        content: bytes = b"example-png-bytes",
    ):
        self.filename = filename
        self.content_type = content_type
        self._content = content
        self._offset = 0

    async def read(self, size: int = -1) -> bytes:
        if self._offset >= len(self._content):
            return b""
        chunk = self._content[self._offset:self._offset + size]
        self._offset += len(chunk)
        return chunk


def _auth(token: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {token}"}


def _dir_is_empty(path: Path) -> bool:
    return not path.exists() or (path.is_dir() and not any(path.iterdir()))


async def test_upload_stock_quantity_negative_returns_422_and_leaves_upload_dir_empty(
    client, test_project, test_user_token, tmp_path, monkeypatch
):
    """stock_quantity=-1 は 422 で拒み、ファイルを置き場に残さない。"""
    monkeypatch.setattr(settings, "UPLOAD_DIR", str(tmp_path))

    response = await client.post(
        f"/api/projects/{test_project.id}/files/upload",
        data={"stock_quantity": "-1"},
        files={"file": ("example.png", b"example-png-bytes", "image/png")},
        headers=_auth(test_user_token),
    )

    assert response.status_code == 422
    assert _dir_is_empty(tmp_path / "projects" / str(test_project.id))


async def test_upload_file_commit_failure_removes_written_file(
    db_session, test_project, test_user, tmp_path, monkeypatch
):
    """create_file_record の commit が例外でも、書いたファイルは残さない。"""
    monkeypatch.setattr(settings, "UPLOAD_DIR", str(tmp_path))
    monkeypatch.setattr(
        db_session,
        "commit",
        AsyncMock(side_effect=RuntimeError("example-db-commit-failure")),
    )

    with pytest.raises(RuntimeError):
        await upload_file(
            db=db_session,
            project_id=test_project.id,
            file=_FakeUpload(),
            user_id=test_user.id,
        )

    assert _dir_is_empty(tmp_path / "projects" / str(test_project.id))


def test_validate_file_name_and_type_filename_over_255_is_rejected():
    """255 文字を超えるファイル名は 400/422 で拒む。"""
    filename = "a" * 252 + ".png"  # 256 文字

    with pytest.raises(HTTPException) as exc_info:
        validate_file_name_and_type(filename, "image/png")

    assert exc_info.value.status_code in (400, 422)


def test_validate_file_name_and_type_content_type_over_100_is_rejected():
    """100 文字を超える Content-Type は 400/422 で拒む。"""
    content_type = "image/" + "a" * 95  # 101 文字

    with pytest.raises(HTTPException) as exc_info:
        validate_file_name_and_type("example.png", content_type)

    assert exc_info.value.status_code in (400, 422)


def test_validate_file_name_and_type_filename_exactly_255_is_allowed():
    """255 文字ちょうどのファイル名は受理する。"""
    filename = "a" * 251 + ".png"  # 255 文字

    validate_file_name_and_type(filename, "image/png")


def test_validate_file_name_and_type_content_type_exactly_100_is_allowed():
    """100 文字ちょうどの Content-Type は受理する。"""
    content_type = "image/" + "a" * 94  # 100 文字

    validate_file_name_and_type("example.png", content_type)


async def test_chunked_upload_filename_over_255_is_rejected_without_session(
    client, test_project, test_user_token, tmp_path, monkeypatch
):
    """255 文字を超えるファイル名はセッションを作らずに 400/422 で拒む。"""
    monkeypatch.setattr(settings, "UPLOAD_DIR", str(tmp_path))

    response = await client.post(
        f"/api/projects/{test_project.id}/files/uploads",
        json={
            "filename": "a" * 252 + ".png",  # 256 文字
            "size": 10,
            "content_type": "image/png",
        },
        headers=_auth(test_user_token),
    )

    assert response.status_code in (400, 422)
    assert _dir_is_empty(tmp_path / ".sessions")


async def test_chunked_upload_content_type_over_100_is_rejected_without_session(
    client, test_project, test_user_token, tmp_path, monkeypatch
):
    """100 文字を超える Content-Type はセッションを作らずに 400/422 で拒む。"""
    monkeypatch.setattr(settings, "UPLOAD_DIR", str(tmp_path))

    response = await client.post(
        f"/api/projects/{test_project.id}/files/uploads",
        json={
            "filename": "example.png",
            "size": 10,
            "content_type": "image/" + "a" * 95,  # 101 文字
        },
        headers=_auth(test_user_token),
    )

    assert response.status_code in (400, 422)
    assert _dir_is_empty(tmp_path / ".sessions")


async def test_text_entry_label_over_255_is_rejected(
    client, test_project, test_user_token
):
    """255 文字を超えるラベルは 400/422 で拒む。"""
    response = await client.post(
        f"/api/projects/{test_project.id}/files/text",
        json={"label": "a" * 256, "content": "example-link"},
        headers=_auth(test_user_token),
    )

    assert response.status_code in (400, 422)


async def test_text_entry_label_exactly_255_is_accepted(
    client, test_project, test_user_token
):
    """255 文字ちょうどのラベルは受理する。"""
    label = "a" * 255

    response = await client.post(
        f"/api/projects/{test_project.id}/files/text",
        json={"label": label, "content": "example-link"},
        headers=_auth(test_user_token),
    )

    assert response.status_code == 201
    assert response.json()["original_name"] == label


async def test_upload_stock_quantity_zero_is_accepted(
    client, test_project, test_user_token, tmp_path, monkeypatch
):
    """stock_quantity=0 は ge=0 の境界として受理する。"""
    monkeypatch.setattr(settings, "UPLOAD_DIR", str(tmp_path))

    response = await client.post(
        f"/api/projects/{test_project.id}/files/upload",
        data={"stock_quantity": "0"},
        files={"file": ("example.png", b"example-png-bytes", "image/png")},
        headers=_auth(test_user_token),
    )

    assert response.status_code == 201
    assert response.json()["stock_quantity"] == 0
