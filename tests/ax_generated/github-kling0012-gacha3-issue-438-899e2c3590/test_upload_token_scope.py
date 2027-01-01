"""アップロード用トークンの権限を絞る（Issue #438）の受け入れ試験。

UPLOAD_BASE_URL を設定して GET /api/uploads/endpoint が出すトークンは
アップロードの道だけで通り、通常の認証 API では 401 になることを確かめる。
実装前は印（scope=upload）が無く、通常のアクセストークンとして通ってしまう。
"""
import pytest

from app.config import settings
from app.services.file_upload import get_file_by_id
from app.utils.security import decode_access_token

UPLOAD_HOST = "https://upload.example.com/gatyabox/"


def _auth(token: str) -> dict:
    return {"Authorization": f"Bearer {token}"}


async def _issue_upload_token(client, login_token: str, monkeypatch) -> str:
    """UPLOAD_BASE_URL を設定した状態で、アップロード用トークンを発行してもらう。"""
    monkeypatch.setattr(settings, "UPLOAD_BASE_URL", UPLOAD_HOST)
    response = await client.get("/api/uploads/endpoint", headers=_auth(login_token))
    assert response.status_code == 200
    token = response.json()["token"]
    assert token
    return token


class TestUploadTokenIsScoped:
    """発行されるトークンそのものの印。"""

    @pytest.mark.asyncio
    async def test_upload_endpoint_marks_token_with_upload_scope(
        self, client, test_user_token, monkeypatch
    ):
        token = await _issue_upload_token(client, test_user_token, monkeypatch)

        payload = decode_access_token(token)

        assert payload is not None
        assert payload.get("scope") == "upload"

    @pytest.mark.asyncio
    async def test_normal_access_token_has_no_upload_scope(self, test_user_token):
        payload = decode_access_token(test_user_token)

        assert payload is not None
        assert payload.get("scope") != "upload"


class TestUploadTokenRejectedByGeneralApis:
    """アップロード用トークンを通常の認証 API に使えないこと（境界）。"""

    @pytest.mark.asyncio
    async def test_upload_token_is_rejected_by_auth_me(
        self, client, test_user_token, monkeypatch
    ):
        token = await _issue_upload_token(client, test_user_token, monkeypatch)

        response = await client.get("/api/auth/me", headers=_auth(token))

        assert response.status_code == 401

    @pytest.mark.asyncio
    async def test_upload_token_cannot_delete_library_file(
        self, client, db_session, test_user_token, test_file, monkeypatch
    ):
        token = await _issue_upload_token(client, test_user_token, monkeypatch)

        response = await client.delete(f"/api/files/{test_file.id}", headers=_auth(token))

        assert response.status_code == 401
        assert await get_file_by_id(db_session, test_file.id) is not None

    @pytest.mark.asyncio
    async def test_upload_token_cannot_delete_project_file(
        self, client, test_user_token, test_project, test_file, monkeypatch
    ):
        token = await _issue_upload_token(client, test_user_token, monkeypatch)

        response = await client.delete(
            f"/api/projects/{test_project.id}/files/{test_file.id}",
            headers=_auth(token),
        )

        assert response.status_code == 401

    @pytest.mark.asyncio
    async def test_upload_token_is_rejected_by_project_file_list(
        self, client, test_user_token, test_project, monkeypatch
    ):
        token = await _issue_upload_token(client, test_user_token, monkeypatch)

        response = await client.get(
            f"/api/projects/{test_project.id}/files", headers=_auth(token)
        )

        assert response.status_code == 401

    @pytest.mark.asyncio
    async def test_upload_token_cannot_update_library_file_stock(
        self, client, test_user_token, test_file, monkeypatch
    ):
        token = await _issue_upload_token(client, test_user_token, monkeypatch)

        response = await client.patch(
            f"/api/files/{test_file.id}/stock",
            json={"stock_quantity": 5},
            headers=_auth(token),
        )

        assert response.status_code == 401

    @pytest.mark.asyncio
    async def test_upload_token_cannot_issue_another_upload_token(
        self, client, test_user_token, monkeypatch
    ):
        token = await _issue_upload_token(client, test_user_token, monkeypatch)

        response = await client.get("/api/uploads/endpoint", headers=_auth(token))

        assert response.status_code == 401


class TestUploadTokenAcceptedByUploadPaths:
    """印付きトークンはアップロード・分割の道だけ通ること。"""

    @pytest.mark.asyncio
    async def test_upload_token_can_upload_project_file(
        self, client, test_user_token, test_project, tmp_path, monkeypatch
    ):
        monkeypatch.setattr(settings, "UPLOAD_DIR", str(tmp_path))
        token = await _issue_upload_token(client, test_user_token, monkeypatch)

        response = await client.post(
            f"/api/projects/{test_project.id}/files/upload",
            files={"file": ("example.pdf", b"example-content", "application/pdf")},
            headers=_auth(token),
        )

        assert response.status_code == 201

    @pytest.mark.asyncio
    async def test_upload_token_can_start_chunked_upload(
        self, client, test_user_token, test_project, tmp_path, monkeypatch
    ):
        monkeypatch.setattr(settings, "UPLOAD_DIR", str(tmp_path))
        monkeypatch.setattr(settings, "UPLOAD_CHUNK_BYTES", 1024)
        token = await _issue_upload_token(client, test_user_token, monkeypatch)

        response = await client.post(
            f"/api/projects/{test_project.id}/files/uploads",
            json={"filename": "example.pdf", "size": 10, "content_type": "application/pdf"},
            headers=_auth(token),
        )

        assert response.status_code == 201


class TestNormalAccessTokenStillWorks:
    """通常のログインのトークンを壊さないこと（境界）。"""

    @pytest.mark.asyncio
    async def test_normal_token_still_reads_auth_me(self, client, test_user_token):
        response = await client.get("/api/auth/me", headers=_auth(test_user_token))

        assert response.status_code == 200

    @pytest.mark.asyncio
    async def test_normal_token_still_uploads_project_file(
        self, client, test_user_token, test_project, tmp_path, monkeypatch
    ):
        monkeypatch.setattr(settings, "UPLOAD_DIR", str(tmp_path))

        response = await client.post(
            f"/api/projects/{test_project.id}/files/upload",
            files={"file": ("example.pdf", b"example-content", "application/pdf")},
            headers=_auth(test_user_token),
        )

        assert response.status_code == 201
