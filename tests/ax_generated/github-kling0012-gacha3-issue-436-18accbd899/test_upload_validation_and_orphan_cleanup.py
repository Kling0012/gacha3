"""ファイルアップロードの検証と、DB 保存失敗時にディスクへ残る孤児ファイルの試験。

対象（master f25b44f 時点の不具合）:
  - 単発アップロードの stock_quantity に下限（ge=0）が無い
  - ファイル名 255 文字・Content-Type 100 文字の上限が無い
  - ChunkedUploadCreate.filename / content_type と TextEntryCreate.label の長さ上限が無い
  - create_file_record や容量確認が失敗すると、先に書いたファイルがディスクに残る

境界（してはいけないこと）:
  - 在庫 0（下限ちょうど）や 255 文字ちょうどのファイル名は断らない
  - Content-Type 100 文字ちょうど・label 255 文字ちょうども断らない
  - 断られたアップロードはファイルを残さない
"""
from __future__ import annotations

from pathlib import Path

import pytest
from app.services import file_upload


PNG_BYTES = b"\x89PNG\r\n\x1a\n" + b"example-small-png"


def _auth(token: str) -> dict:
    return {"Authorization": f"Bearer {token}"}


def _files_under(root: Path) -> list[Path]:
    if not root.exists():
        return []
    return [path for path in root.rglob("*") if path.is_file()]


@pytest.fixture(autouse=True)
def isolated_upload_dir(tmp_path, monkeypatch):
    """アップロード先を毎回の一時ディレクトリへ向ける（本物の uploads/ に触れない）。"""
    upload_dir = tmp_path / "uploads"
    monkeypatch.setattr(file_upload.settings, "UPLOAD_DIR", str(upload_dir))
    return upload_dir


@pytest.fixture
def client_without_exception_propagation(client):
    """アプリ内の例外を 500 応答として受け取る（ASGI の試験で例外を投げさせない）。"""
    client._transport.raise_app_exceptions = False
    return client


def _project_upload_dir(upload_root: Path, project_id: int) -> Path:
    return upload_root / "projects" / str(project_id)


class TestSingleUploadStockValidation:
    @pytest.mark.asyncio
    async def test_upload_with_negative_stock_is_rejected_with_422_and_leaves_no_file(
        self, client_without_exception_propagation, test_project, test_user_token, isolated_upload_dir
    ):
        """stock_quantity=-1 の小さな png は 422 で断られ、置き場は空のまま。"""
        response = await client_without_exception_propagation.post(
            f"/api/projects/{test_project.id}/files/upload",
            data={"stock_quantity": "-1"},
            files={"file": ("example.png", PNG_BYTES, "image/png")},
            headers=_auth(test_user_token),
        )

        assert response.status_code == 422
        assert _files_under(_project_upload_dir(isolated_upload_dir, test_project.id)) == []

    @pytest.mark.asyncio
    async def test_upload_with_zero_stock_is_accepted(
        self, client_without_exception_propagation, test_project, test_user_token
    ):
        """在庫 0 は下限ちょうどなので 201 で受け付ける（ge=1 にしない）。"""
        response = await client_without_exception_propagation.post(
            f"/api/projects/{test_project.id}/files/upload",
            data={"stock_quantity": "0"},
            files={"file": ("example.png", PNG_BYTES, "image/png")},
            headers=_auth(test_user_token),
        )

        assert response.status_code == 201
        assert response.json()["stock_quantity"] == 0


class TestFileNameAndTypeLengthValidation:
    @pytest.mark.asyncio
    async def test_upload_with_filename_longer_than_255_is_rejected_without_file(
        self, client_without_exception_propagation, test_project, test_user_token, isolated_upload_dir
    ):
        """255 文字を超えるファイル名は 4xx で断られ、置き場にファイルを残さない。"""
        long_name = "example-" + "a" * 244 + ".png"
        assert len(long_name) == 256

        response = await client_without_exception_propagation.post(
            f"/api/projects/{test_project.id}/files/upload",
            files={"file": (long_name, PNG_BYTES, "image/png")},
            headers=_auth(test_user_token),
        )

        assert 400 <= response.status_code < 500
        assert _files_under(_project_upload_dir(isolated_upload_dir, test_project.id)) == []

    @pytest.mark.asyncio
    async def test_upload_with_filename_of_exactly_255_is_accepted(
        self, client_without_exception_propagation, test_project, test_user_token
    ):
        """255 文字ちょうどのファイル名は上限内なので 201 で受け付ける。"""
        max_name = "example-" + "a" * 243 + ".png"
        assert len(max_name) == 255

        response = await client_without_exception_propagation.post(
            f"/api/projects/{test_project.id}/files/upload",
            files={"file": (max_name, PNG_BYTES, "image/png")},
            headers=_auth(test_user_token),
        )

        assert response.status_code == 201
        assert response.json()["original_name"] == max_name

    @pytest.mark.asyncio
    async def test_upload_with_content_type_longer_than_100_is_rejected_without_file(
        self, client_without_exception_propagation, test_project, test_user_token, isolated_upload_dir
    ):
        """100 文字を超える Content-Type は 4xx で断られ、置き場にファイルを残さない。"""
        long_type = "image/" + "x" * 95
        assert len(long_type) == 101

        response = await client_without_exception_propagation.post(
            f"/api/projects/{test_project.id}/files/upload",
            files={"file": ("example.png", PNG_BYTES, long_type)},
            headers=_auth(test_user_token),
        )

        assert 400 <= response.status_code < 500
        assert _files_under(_project_upload_dir(isolated_upload_dir, test_project.id)) == []

    @pytest.mark.asyncio
    async def test_upload_with_content_type_of_exactly_100_is_accepted(
        self, client_without_exception_propagation, test_project, test_user_token
    ):
        """100 文字ちょうどの Content-Type は上限内なので 201 で受け付ける。"""
        max_type = "image/" + "x" * 94
        assert len(max_type) == 100

        response = await client_without_exception_propagation.post(
            f"/api/projects/{test_project.id}/files/upload",
            files={"file": ("example.png", PNG_BYTES, max_type)},
            headers=_auth(test_user_token),
        )

        assert response.status_code == 201
        assert response.json()["mime_type"] == max_type

    @pytest.mark.asyncio
    async def test_chunked_upload_with_filename_longer_than_255_is_rejected(
        self, client_without_exception_propagation, test_project, test_user_token
    ):
        """分割アップロードの開始時に 255 文字超のファイル名は 422 で断られる。"""
        response = await client_without_exception_propagation.post(
            f"/api/projects/{test_project.id}/files/uploads",
            json={
                "filename": "example-" + "a" * 244 + ".png",
                "size": 16,
                "content_type": "image/png",
            },
            headers=_auth(test_user_token),
        )

        assert response.status_code == 422

    @pytest.mark.asyncio
    async def test_chunked_upload_with_content_type_longer_than_100_is_rejected(
        self, client_without_exception_propagation, test_project, test_user_token
    ):
        """分割アップロードの開始時に 100 文字超の Content-Type は 422 で断られる。"""
        response = await client_without_exception_propagation.post(
            f"/api/projects/{test_project.id}/files/uploads",
            json={
                "filename": "example.png",
                "size": 16,
                "content_type": "image/" + "x" * 95,
            },
            headers=_auth(test_user_token),
        )

        assert response.status_code == 422

    @pytest.mark.asyncio
    async def test_text_entry_with_label_longer_than_255_is_rejected(
        self, client_without_exception_propagation, test_project, test_user_token
    ):
        """テキスト項目の label が 255 文字を超えると 422 で断られる。"""
        response = await client_without_exception_propagation.post(
            f"/api/projects/{test_project.id}/files/text",
            json={"label": "example-" + "a" * 248, "content": "https://example.com/dl"},
            headers=_auth(test_user_token),
        )

        assert response.status_code == 422

    @pytest.mark.asyncio
    async def test_text_entry_with_label_of_exactly_255_is_accepted(
        self, client_without_exception_propagation, test_project, test_user_token
    ):
        """255 文字ちょうどの label は上限内なので 201 で受け付ける。"""
        max_label = "example-" + "a" * 247
        assert len(max_label) == 255

        response = await client_without_exception_propagation.post(
            f"/api/projects/{test_project.id}/files/text",
            json={"label": max_label, "content": "https://example.com/dl"},
            headers=_auth(test_user_token),
        )

        assert response.status_code == 201
        assert response.json()["original_name"] == max_label


class TestOrphanFileCleanupOnDatabaseFailure:
    @pytest.mark.asyncio
    async def test_upload_file_removes_written_file_when_create_file_record_raises(
        self, db_session, test_project, test_user, isolated_upload_dir, monkeypatch
    ):
        """create_file_record が例外を出しても、ディスクへ書いたファイルは残らない。"""
        class ExampleUpload:
            filename = "example.png"
            content_type = "image/png"

            def __init__(self) -> None:
                self._sent = False

            async def read(self, size: int = -1) -> bytes:
                if self._sent:
                    return b""
                self._sent = True
                return PNG_BYTES

        async def explode(*args, **kwargs):
            raise RuntimeError("example database failure")

        monkeypatch.setattr(file_upload, "create_file_record", explode)

        with pytest.raises(RuntimeError, match="example database failure"):
            await file_upload.upload_file(
                db=db_session,
                project_id=test_project.id,
                file=ExampleUpload(),
                user_id=test_user.id,
            )

        assert _files_under(_project_upload_dir(isolated_upload_dir, test_project.id)) == []

    @pytest.mark.asyncio
    async def test_upload_file_removes_written_file_when_storage_quota_check_raises(
        self, db_session, test_project, test_user, isolated_upload_dir, monkeypatch
    ):
        """容量確認が HTTP 以外の例外（DB 障害）で落ちても、書いたファイルは残らない。"""
        class ExampleUpload:
            filename = "example.png"
            content_type = "image/png"

            def __init__(self) -> None:
                self._sent = False

            async def read(self, size: int = -1) -> bytes:
                if self._sent:
                    return b""
                self._sent = True
                return PNG_BYTES

        async def explode(*args, **kwargs):
            raise RuntimeError("example quota database failure")

        monkeypatch.setattr(file_upload, "check_storage_quota", explode)

        with pytest.raises(RuntimeError, match="example quota database failure"):
            await file_upload.upload_file(
                db=db_session,
                project_id=test_project.id,
                file=ExampleUpload(),
                user_id=test_user.id,
            )

        assert _files_under(_project_upload_dir(isolated_upload_dir, test_project.id)) == []
