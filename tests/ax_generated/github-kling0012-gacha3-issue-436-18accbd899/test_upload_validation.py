"""単発アップロードの在庫数・ファイル名・Content-Type の検証と、失敗時の後片付け。"""
import pytest

from app.config import settings
from app.services import file_upload

PNG_BYTES = b"\x89PNG\r\n\x1a\n" + b"0" * 16
LONG_CONTENT_TYPE = "image/" + "a" * 95  # 101 文字
MAX_CONTENT_TYPE = "image/" + "a" * 94  # 100 文字


def _files_under(path):
    return sorted(str(entry) for entry in path.rglob("*") if entry.is_file())


@pytest.fixture
def upload_dir(tmp_path, monkeypatch):
    """UPLOAD_DIR を一時ディレクトリに向ける。"""
    monkeypatch.setattr(settings, "UPLOAD_DIR", str(tmp_path))
    return tmp_path


async def _upload(
    client,
    token,
    project_id,
    *,
    filename="test.png",
    content_type="image/png",
    stock_quantity=None,
):
    data = {} if stock_quantity is None else {"stock_quantity": str(stock_quantity)}
    return await client.post(
        f"/api/projects/{project_id}/files/upload",
        data=data,
        files={"file": (filename, PNG_BYTES, content_type)},
        headers={"Authorization": f"Bearer {token}"},
    )


class TestUploadStockQuantity:
    async def test_upload_negative_stock_quantity_returns_422(
        self, client, test_project, test_user_token, upload_dir
    ):
        response = await _upload(
            client, test_user_token, test_project.id, stock_quantity=-1
        )

        assert response.status_code == 422

    async def test_upload_negative_stock_quantity_leaves_upload_dir_empty(
        self, client, test_project, test_user_token, upload_dir
    ):
        await _upload(client, test_user_token, test_project.id, stock_quantity=-1)

        assert _files_under(upload_dir) == []


class TestUploadFailureCleanup:
    async def test_upload_file_record_failure_leaves_no_file(
        self, client, test_project, test_user_token, upload_dir, monkeypatch
    ):
        async def failing_create_file_record(*args, **kwargs):
            raise RuntimeError("example-database-error")

        monkeypatch.setattr(
            file_upload, "create_file_record", failing_create_file_record
        )

        with pytest.raises(RuntimeError, match="example-database-error"):
            await _upload(client, test_user_token, test_project.id)

        assert _files_under(upload_dir) == []


class TestUploadFilenameLength:
    async def test_upload_filename_over_255_is_rejected_before_writing(
        self, client, test_project, test_user_token, upload_dir
    ):
        response = await _upload(
            client,
            test_user_token,
            test_project.id,
            filename="a" * 252 + ".png",  # 256 文字
        )

        assert response.status_code in (400, 422)
        assert _files_under(upload_dir) == []

    async def test_upload_filename_exactly_255_is_accepted(
        self, client, test_project, test_user_token, upload_dir
    ):
        response = await _upload(
            client,
            test_user_token,
            test_project.id,
            filename="a" * 251 + ".png",  # 255 文字
        )

        assert response.status_code == 201


class TestUploadContentTypeLength:
    async def test_upload_content_type_over_100_is_rejected_before_writing(
        self, client, test_project, test_user_token, upload_dir
    ):
        response = await _upload(
            client,
            test_user_token,
            test_project.id,
            content_type=LONG_CONTENT_TYPE,
        )

        assert response.status_code in (400, 422)
        assert _files_under(upload_dir) == []

    async def test_upload_content_type_exactly_100_is_accepted(
        self, client, test_project, test_user_token, upload_dir
    ):
        response = await _upload(
            client,
            test_user_token,
            test_project.id,
            content_type=MAX_CONTENT_TYPE,
        )

        assert response.status_code == 201
