"""Issue 436: アップロードの検証と、DB 保存が失敗した時の後片付け。

確かめること:
- 単発アップロードの stock_quantity=-1 は 422 で弾かれ、ファイルを書かない。
- create_file_record が例外を出した時、書いたファイルは残らない。
- 255 文字超のファイル名・100 文字超の Content-Type は受け付けない。
- 分割アップロードの filename・content_type と、テキスト景品の label も長さ上限で弾く。
"""
from unittest.mock import AsyncMock

import pytest
from fastapi import HTTPException
from httpx import ASGITransport, AsyncClient

from app.config import settings
from app.database import get_db
from app.main import app
from app.services.file_upload import upload_file, validate_file_name_and_type


PNG_BYTES = b"\x89PNG\r\n\x1a\n" + b"example-png"


class _FakeUpload:
    """UploadFile の最小の偽物。read() を一度だけ呼ぶと中身を返す。"""

    def __init__(self, filename: str, content_type: str, data: bytes):
        self.filename = filename
        self.content_type = content_type
        self._data = data

    async def read(self, size: int = -1) -> bytes:
        data, self._data = self._data, b""
        return data


def _auth(token: str) -> dict:
    return {"Authorization": f"Bearer {token}"}


@pytest.fixture
async def api_client(db_session):
    """DB を差し替え、サーバ例外を 500 応答に変える HTTP クライアント。"""

    async def override_get_db():
        yield db_session

    app.dependency_overrides[get_db] = override_get_db
    transport = ASGITransport(app=app, raise_app_exceptions=False)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        yield client
    app.dependency_overrides.clear()


async def test_upload_project_file_negative_stock_is_rejected_and_writes_no_file(
    api_client, test_project, test_user_token, tmp_path, monkeypatch
):
    """stock_quantity=-1 は 422 で弾かれ、アップロード置き場に何も残らない。"""
    monkeypatch.setattr(settings, "UPLOAD_DIR", str(tmp_path))

    response = await api_client.post(
        f"/api/projects/{test_project.id}/files/upload",
        files={"file": ("example.png", PNG_BYTES, "image/png")},
        data={"stock_quantity": "-1"},
        headers=_auth(test_user_token),
    )

    assert response.status_code == 422
    assert list(tmp_path.rglob("*")) == []


async def test_upload_file_create_record_failure_removes_written_file(
    db_session, test_project, test_user, tmp_path, monkeypatch
):
    """create_file_record の中で例外が出ても、書いたファイルは消えて例外はそのまま出る。"""
    monkeypatch.setattr(settings, "UPLOAD_DIR", str(tmp_path))
    monkeypatch.setattr(
        db_session,
        "commit",
        AsyncMock(side_effect=RuntimeError("example-commit-failure")),
    )

    with pytest.raises(RuntimeError, match="example-commit-failure"):
        await upload_file(
            db=db_session,
            project_id=test_project.id,
            file=_FakeUpload("example.png", "image/png", PNG_BYTES),
            user_id=test_user.id,
        )

    assert [path for path in tmp_path.rglob("*") if path.is_file()] == []


def test_validate_file_name_and_type_overlong_filename_raises_400_or_422():
    """255 文字を超えるファイル名は 400/422 で断る。"""
    overlong_name = "a" * 252 + ".png"  # 256 文字

    with pytest.raises(HTTPException) as exc_info:
        validate_file_name_and_type(overlong_name, "image/png")

    assert exc_info.value.status_code in (400, 422)


def test_validate_file_name_and_type_overlong_content_type_raises_400_or_422():
    """100 文字を超える Content-Type は 400/422 で断る。"""
    overlong_content_type = "image/" + "a" * 95  # 101 文字

    with pytest.raises(HTTPException) as exc_info:
        validate_file_name_and_type("example.png", overlong_content_type)

    assert exc_info.value.status_code in (400, 422)


async def test_upload_project_file_overlong_filename_is_rejected_and_writes_no_file(
    api_client, test_project, test_user_token, tmp_path, monkeypatch
):
    """255 文字超のファイル名は受け付けず、ファイルも書かない。"""
    monkeypatch.setattr(settings, "UPLOAD_DIR", str(tmp_path))

    response = await api_client.post(
        f"/api/projects/{test_project.id}/files/upload",
        files={"file": ("a" * 252 + ".png", PNG_BYTES, "image/png")},
        headers=_auth(test_user_token),
    )

    assert response.status_code in (400, 422)
    assert list(tmp_path.rglob("*")) == []


async def test_chunked_upload_overlong_filename_is_rejected(
    api_client, test_project, test_user_token, tmp_path, monkeypatch
):
    """分割アップロードの作成で 255 文字超の filename は 400/422 で弾く。"""
    monkeypatch.setattr(settings, "UPLOAD_DIR", str(tmp_path))

    response = await api_client.post(
        f"/api/projects/{test_project.id}/files/uploads",
        json={
            "filename": "a" * 252 + ".png",
            "size": 1024,
            "content_type": "image/png",
            "stock_quantity": 0,
        },
        headers=_auth(test_user_token),
    )

    assert response.status_code in (400, 422)
    assert list(tmp_path.rglob("*")) == []


async def test_chunked_upload_overlong_content_type_is_rejected(
    api_client, test_project, test_user_token, tmp_path, monkeypatch
):
    """分割アップロードの作成で 100 文字超の content_type は 400/422 で弾く。"""
    monkeypatch.setattr(settings, "UPLOAD_DIR", str(tmp_path))

    response = await api_client.post(
        f"/api/projects/{test_project.id}/files/uploads",
        json={
            "filename": "example.png",
            "size": 1024,
            "content_type": "image/" + "a" * 95,
            "stock_quantity": 0,
        },
        headers=_auth(test_user_token),
    )

    assert response.status_code in (400, 422)
    assert list(tmp_path.rglob("*")) == []


async def test_text_entry_overlong_label_is_rejected(
    api_client, test_project, test_user_token
):
    """テキスト景品の 255 文字超の label は 400/422 で弾く。"""
    response = await api_client.post(
        f"/api/projects/{test_project.id}/files/text",
        json={
            "label": "a" * 256,
            "content": "https://example.com/example",
            "stock_quantity": 0,
        },
        headers=_auth(test_user_token),
    )

    assert response.status_code in (400, 422)
