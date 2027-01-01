"""
Tests for GET /api/uploads/endpoint (upload URL issuance and use).
"""
import pytest

from app.utils.security import decode_access_token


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
        from app.config import settings as app_settings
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
        """With UPLOAD_BASE_URL set, a normalized base URL and an upload-scoped
        token for the upload host (with the user as subject) are issued."""
        from app.config import settings as app_settings
        monkeypatch.setattr(app_settings, "UPLOAD_BASE_URL", "https://upload.klinglab.site/gatyabox/")

        response = await client.get(
            "/api/uploads/endpoint",
            headers={"Authorization": f"Bearer {test_user_token}"},
        )

        assert response.status_code == 200
        body = response.json()
        # Trailing slash stripped so clients can append paths directly
        assert body["base_url"] == "https://upload.klinglab.site/gatyabox"
        assert body["expires_in"] == app_settings.ACCESS_TOKEN_EXPIRE_MINUTES * 60
        # The issued token authenticates as the requesting user on the upload host
        payload = decode_access_token(body["token"])
        assert int(payload["sub"]) == test_user.id
        assert payload["type"] == "access"
        assert payload["scope"] == "upload"
