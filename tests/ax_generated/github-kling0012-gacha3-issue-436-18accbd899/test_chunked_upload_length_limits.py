"""分割アップロードの作成リクエスト（ChunkedUploadCreate）の長さ上限。"""
import pytest

from app.config import settings

FILENAME = "sample.png"
CONTENT_TYPE = "image/png"
LONG_FILENAME = "a" * 252 + ".png"  # 256 文字
MAX_FILENAME = "a" * 251 + ".png"  # 255 文字
LONG_CONTENT_TYPE = "image/" + "a" * 95  # 101 文字


@pytest.fixture
def upload_dir(tmp_path, monkeypatch):
    """UPLOAD_DIR を一時ディレクトリに向ける。"""
    monkeypatch.setattr(settings, "UPLOAD_DIR", str(tmp_path))
    return tmp_path


async def _create_session(client, token, project_id, **overrides):
    body = {
        "filename": FILENAME,
        "size": 1,
        "content_type": CONTENT_TYPE,
        "stock_quantity": None,
    }
    body.update(overrides)
    return await client.post(
        f"/api/projects/{project_id}/files/uploads",
        json=body,
        headers={"Authorization": f"Bearer {token}"},
    )


class TestChunkedUploadLengthLimits:
    async def test_chunked_upload_filename_over_255_returns_422(
        self, client, test_project, test_user_token, upload_dir
    ):
        response = await _create_session(
            client, test_user_token, test_project.id, filename=LONG_FILENAME
        )

        assert response.status_code == 422

    async def test_chunked_upload_content_type_over_100_returns_422(
        self, client, test_project, test_user_token, upload_dir
    ):
        response = await _create_session(
            client, test_user_token, test_project.id, content_type=LONG_CONTENT_TYPE
        )

        assert response.status_code == 422

    async def test_chunked_upload_filename_exactly_255_is_accepted(
        self, client, test_project, test_user_token, upload_dir
    ):
        response = await _create_session(
            client, test_user_token, test_project.id, filename=MAX_FILENAME
        )

        assert response.status_code == 201
