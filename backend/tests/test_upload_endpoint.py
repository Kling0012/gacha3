"""
Tests for GET /api/uploads/endpoint (upload URL issuance and use).
"""
from datetime import datetime, timedelta, timezone

import jwt
import pytest

from app.config import settings as app_settings
from app.utils.security import (
    create_access_token,
    create_refresh_token,
    create_upload_token,
    decode_access_token,
    decode_upload_token,
)


class TestUploadEndpoint:
    """Test upload endpoint issuance (URL issuance)."""

    @pytest.mark.asyncio
    async def test_requires_authentication(self, client):
        """Unauthenticated requests are rejected."""
        response = await client.get("/api/uploads/endpoint")

        assert response.status_code == 401

    @pytest.mark.asyncio
    async def test_same_origin_when_no_direct_host(self, client, test_user_token, monkeypatch):
        """With UPLOAD_BASE_URL unset, clients are told to upload same-origin."""
        monkeypatch.setattr(app_settings, "UPLOAD_BASE_URL", "")

        response = await client.get(
            "/api/uploads/endpoint",
            headers={"Authorization": f"Bearer {test_user_token}"},
        )

        assert response.status_code == 200
        assert response.json() == {"base_url": None, "token": None, "expires_in": None}

    @pytest.mark.asyncio
    async def test_issues_base_url_and_bearer_token(
        self, client, test_user_token, test_user, monkeypatch
    ):
        """With UPLOAD_BASE_URL set, a normalized base URL and a short-lived
        upload-scoped token (with the user as subject) are issued."""
        monkeypatch.setattr(app_settings, "UPLOAD_BASE_URL", "https://upload.klinglab.site/gatyabox/")

        response = await client.get(
            "/api/uploads/endpoint",
            headers={"Authorization": f"Bearer {test_user_token}"},
        )

        assert response.status_code == 200
        body = response.json()
        # Trailing slash stripped so clients can append paths directly
        assert body["base_url"] == "https://upload.klinglab.site/gatyabox"
        assert body["expires_in"] == app_settings.UPLOAD_TOKEN_EXPIRE_MINUTES * 60
        assert body["expires_in"] < app_settings.ACCESS_TOKEN_EXPIRE_MINUTES * 60
        # The issued token is upload-scoped and rejected as a general access token
        assert decode_access_token(body["token"]) is None
        payload = decode_upload_token(body["token"])
        assert payload is not None
        assert int(payload["sub"]) == test_user.id
        assert payload["type"] == "upload"

    @pytest.mark.asyncio
    async def test_upload_token_rejected_on_non_upload_routes(
        self, client, test_user_token, test_project, monkeypatch
    ):
        """Tokens from GET /api/uploads/endpoint must be rejected with HTTP 401
        on non-upload API routes such as GET /api/auth/me."""
        monkeypatch.setattr(app_settings, "UPLOAD_BASE_URL", "https://upload.klinglab.site/gatyabox")

        endpoint_resp = await client.get(
            "/api/uploads/endpoint",
            cookies={"access_token": test_user_token},
        )
        assert endpoint_resp.status_code == 200
        upload_token = endpoint_resp.json()["token"]
        assert upload_token

        # Clear any cookies on the test client so only the upload Bearer token is sent
        client.cookies.clear()
        upload_headers = {"Authorization": f"Bearer {upload_token}"}

        me_resp = await client.get("/api/auth/me", headers=upload_headers)
        assert me_resp.status_code == 401

        reissue_resp = await client.get("/api/uploads/endpoint", headers=upload_headers)
        assert reissue_resp.status_code == 401

        list_files_resp = await client.get("/api/files", headers=upload_headers)
        assert list_files_resp.status_code == 401

        project_files_resp = await client.get(
            f"/api/projects/{test_project.id}/files",
            headers=upload_headers,
        )
        assert project_files_resp.status_code == 401

    @pytest.mark.asyncio
    async def test_upload_token_authenticates_direct_file_upload(
        self, client, test_user_token, test_project, monkeypatch, tmp_path
    ):
        """Upload-scoped tokens succeed on POST /api/projects/{id}/files/upload."""
        monkeypatch.setattr(app_settings, "UPLOAD_BASE_URL", "https://upload.klinglab.site/gatyabox")
        monkeypatch.setattr(app_settings, "UPLOAD_DIR", str(tmp_path))

        endpoint_resp = await client.get(
            "/api/uploads/endpoint",
            headers={"Authorization": f"Bearer {test_user_token}"},
        )
        assert endpoint_resp.status_code == 200
        upload_token = endpoint_resp.json()["token"]

        upload_resp = await client.post(
            f"/api/projects/{test_project.id}/files/upload",
            files={"file": ("hello.txt", b"hello upload", "text/plain")},
            headers={"Authorization": f"Bearer {upload_token}"},
        )
        assert upload_resp.status_code == 201
        assert upload_resp.json()["original_name"] == "hello.txt"

    @pytest.mark.asyncio
    async def test_upload_token_authenticates_chunked_upload_routes(
        self, client, test_user_token, test_project, monkeypatch, tmp_path
    ):
        """Upload-scoped tokens succeed across all chunked upload routes."""
        monkeypatch.setattr(app_settings, "UPLOAD_BASE_URL", "https://upload.klinglab.site/gatyabox")
        monkeypatch.setattr(app_settings, "UPLOAD_DIR", str(tmp_path))

        endpoint_resp = await client.get(
            "/api/uploads/endpoint",
            headers={"Authorization": f"Bearer {test_user_token}"},
        )
        assert endpoint_resp.status_code == 200
        upload_token = endpoint_resp.json()["token"]
        upload_headers = {"Authorization": f"Bearer {upload_token}"}

        data = b"chunked upload payload"

        # Project chunked upload: create -> put chunk -> status -> complete
        start_resp = await client.post(
            f"/api/projects/{test_project.id}/files/uploads",
            json={"filename": "chunked.txt", "size": len(data), "content_type": "text/plain"},
            headers=upload_headers,
        )
        assert start_resp.status_code == 201
        upload_id = start_resp.json()["upload_id"]

        put_resp = await client.put(
            f"/api/uploads/{upload_id}/chunks/0",
            content=data,
            headers=upload_headers,
        )
        assert put_resp.status_code == 204

        status_resp = await client.get(
            f"/api/uploads/{upload_id}",
            headers=upload_headers,
        )
        assert status_resp.status_code == 200
        assert status_resp.json()["received"] == [0]

        complete_resp = await client.post(
            f"/api/uploads/{upload_id}/complete",
            headers=upload_headers,
        )
        assert complete_resp.status_code == 201
        assert complete_resp.json()["original_name"] == "chunked.txt"

        # Library chunked upload + abort
        lib_start_resp = await client.post(
            "/api/files/uploads",
            json={"filename": "abort.txt", "size": len(data), "content_type": "text/plain"},
            headers=upload_headers,
        )
        assert lib_start_resp.status_code == 201
        abort_id = lib_start_resp.json()["upload_id"]

        abort_resp = await client.delete(
            f"/api/uploads/{abort_id}",
            headers=upload_headers,
        )
        assert abort_resp.status_code == 204

    @pytest.mark.asyncio
    async def test_same_origin_cookie_auth_still_works_and_rejects_upload_token_cookie(
        self, client, test_user, test_user_token, test_project, monkeypatch, tmp_path
    ):
        """Standard HttpOnly access cookie keeps working for both normal and upload
        routes, while an upload token placed in the cookie is rejected."""
        monkeypatch.setattr(app_settings, "UPLOAD_DIR", str(tmp_path))

        # Standard access cookie works on /api/auth/me and upload endpoint
        me_resp = await client.get(
            "/api/auth/me",
            cookies={"access_token": test_user_token},
        )
        assert me_resp.status_code == 200

        upload_resp = await client.post(
            f"/api/projects/{test_project.id}/files/upload",
            files={"file": ("cookie.txt", b"cookie upload", "text/plain")},
            cookies={"access_token": test_user_token},
        )
        assert upload_resp.status_code == 201

        # Upload token placed in the access_token cookie is rejected everywhere
        upload_token = create_upload_token(test_user.id)
        client.cookies.clear()
        bad_cookie_me = await client.get(
            "/api/auth/me",
            cookies={"access_token": upload_token},
        )
        assert bad_cookie_me.status_code == 401

        bad_cookie_upload = await client.post(
            f"/api/projects/{test_project.id}/files/upload",
            files={"file": ("bad.txt", b"nope", "text/plain")},
            cookies={"access_token": upload_token},
        )
        assert bad_cookie_upload.status_code == 401

    def test_token_decoders_enforce_token_type(self):
        """decode_access_token and decode_upload_token strictly enforce the type claim."""
        access_tok = create_access_token({"sub": 42})
        upload_tok = create_upload_token(42)
        refresh_tok = create_refresh_token(42)
        untyped_tok = jwt.encode(
            {"sub": "42", "exp": datetime.now(timezone.utc) + timedelta(minutes=5)},
            app_settings.SECRET_KEY,
            algorithm=app_settings.ALGORITHM,
        )

        assert decode_access_token(access_tok)["sub"] == 42
        assert decode_access_token(upload_tok) is None
        assert decode_access_token(refresh_tok) is None
        assert decode_access_token(untyped_tok) is None

        assert decode_upload_token(upload_tok)["sub"] == 42
        assert decode_upload_token(access_tok) is None
        assert decode_upload_token(refresh_tok) is None
        assert decode_upload_token(untyped_tok) is None
