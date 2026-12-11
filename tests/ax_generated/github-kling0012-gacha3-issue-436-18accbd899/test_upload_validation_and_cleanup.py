"""受け入れ試験: アップロードの入力検証と、DB 保存に失敗した時の後片付け。"""
import io
from pathlib import Path

import pytest
from httpx import ASGITransport, AsyncClient
from starlette.datastructures import Headers, UploadFile

from app.config import settings
from app.database import get_db
from app.main import app
from app.services import file_upload as file_upload_service

PNG_BYTES = b"\x89PNG\r\n\x1a\n" + b"example-small-png"
TOO_LONG_FILENAME = ("example-" + "a" * 260) + ".png"
TOO_LONG_CONTENT_TYPE = "image/example-" + "a" * 100


def _auth(token: str) -> dict:
    return {"Authorization": f"Bearer {token}"}


def _files_under(root: Path) -> list[Path]:
    if not root.exists():
        return []
    return [path for path in root.rglob("*") if path.is_file()]


@pytest.fixture
async def no_raise_client(db_session):
    """500 を例外にせず、応答として受け取れる試験用の client。"""

    async def override_get_db():
        yield db_session

    app.dependency_overrides[get_db] = override_get_db
    transport = ASGITransport(app=app, raise_app_exceptions=False)
    async with AsyncClient(transport=transport, base_url="http://test") as ac:
        yield ac
    app.dependency_overrides.clear()


async def _upload_single(
    client,
    token: str,
    project_id: int,
    *,
    filename: str = "small.png",
    content_type: str = "image/png",
    stock_quantity: int | None = None,
):
    data = {} if stock_quantity is None else {"stock_quantity": str(stock_quantity)}
    return await client.post(
        f"/api/projects/{project_id}/files/upload",
        data=data,
        files={"file": (filename, PNG_BYTES, content_type)},
        headers=_auth(token),
    )


async def _start_chunked(
    client,
    token: str,
    project_id: int,
    *,
    filename: str = "sample.png",
    content_type: str = "image/png",
):
    return await client.post(
        f"/api/projects/{project_id}/files/uploads",
        json={
            "filename": filename,
            "size": len(PNG_BYTES),
            "content_type": content_type,
        },
        headers=_auth(token),
    )


async def test_single_upload_negative_stock_returns_422(
    no_raise_client, test_project, test_user_token, monkeypatch, tmp_path
):
    monkeypatch.setattr(settings, "UPLOAD_DIR", str(tmp_path))

    response = await _upload_single(
        no_raise_client, test_user_token, test_project.id, stock_quantity=-1
    )

    assert response.status_code == 422


async def test_single_upload_negative_stock_leaves_project_upload_dir_empty(
    no_raise_client, test_project, test_user_token, monkeypatch, tmp_path
):
    monkeypatch.setattr(settings, "UPLOAD_DIR", str(tmp_path))
    project_id = test_project.id

    await _upload_single(
        no_raise_client, test_user_token, project_id, stock_quantity=-1
    )

    project_dir = tmp_path / "projects" / str(project_id)
    assert _files_under(project_dir) == []


async def test_upload_file_unlinks_file_when_create_file_record_raises(
    db_session, test_user, test_project, monkeypatch, tmp_path
):
    monkeypatch.setattr(settings, "UPLOAD_DIR", str(tmp_path))

    async def failing_create_file_record(**kwargs):
        raise RuntimeError("example-db-failure")

    monkeypatch.setattr(
        file_upload_service, "create_file_record", failing_create_file_record
    )

    upload = UploadFile(
        file=io.BytesIO(PNG_BYTES),
        filename="small.png",
        headers=Headers({"content-type": "image/png"}),
    )

    with pytest.raises(RuntimeError, match="example-db-failure"):
        await file_upload_service.upload_file(
            db=db_session,
            project_id=test_project.id,
            file=upload,
            user_id=test_user.id,
        )

    project_dir = tmp_path / "projects" / str(test_project.id)
    assert _files_under(project_dir) == []


async def test_single_upload_rejects_filename_longer_than_255(
    client, test_project, test_user_token, monkeypatch, tmp_path
):
    monkeypatch.setattr(settings, "UPLOAD_DIR", str(tmp_path))

    response = await _upload_single(
        client, test_user_token, test_project.id, filename=TOO_LONG_FILENAME
    )

    assert response.status_code in (400, 422)


async def test_single_upload_rejects_content_type_longer_than_100(
    client, test_project, test_user_token, monkeypatch, tmp_path
):
    monkeypatch.setattr(settings, "UPLOAD_DIR", str(tmp_path))

    response = await _upload_single(
        client, test_user_token, test_project.id, content_type=TOO_LONG_CONTENT_TYPE
    )

    assert response.status_code in (400, 422)


async def test_single_upload_rejected_filename_leaves_project_upload_dir_empty(
    client, test_project, test_user_token, monkeypatch, tmp_path
):
    monkeypatch.setattr(settings, "UPLOAD_DIR", str(tmp_path))

    await _upload_single(
        client, test_user_token, test_project.id, filename=TOO_LONG_FILENAME
    )

    project_dir = tmp_path / "projects" / str(test_project.id)
    assert _files_under(project_dir) == []


async def test_chunked_upload_create_rejects_filename_longer_than_255(
    client, test_project, test_user_token, monkeypatch, tmp_path
):
    monkeypatch.setattr(settings, "UPLOAD_DIR", str(tmp_path))

    response = await _start_chunked(
        client, test_user_token, test_project.id, filename=TOO_LONG_FILENAME
    )

    assert response.status_code in (400, 422)


async def test_chunked_upload_create_rejects_content_type_longer_than_100(
    client, test_project, test_user_token, monkeypatch, tmp_path
):
    monkeypatch.setattr(settings, "UPLOAD_DIR", str(tmp_path))

    response = await _start_chunked(
        client, test_user_token, test_project.id, content_type=TOO_LONG_CONTENT_TYPE
    )

    assert response.status_code in (400, 422)


async def test_chunked_upload_rejected_filename_creates_no_session_dir(
    client, test_project, test_user_token, monkeypatch, tmp_path
):
    monkeypatch.setattr(settings, "UPLOAD_DIR", str(tmp_path))

    await _start_chunked(
        client, test_user_token, test_project.id, filename=TOO_LONG_FILENAME
    )

    sessions_root = tmp_path / ".sessions"
    session_dirs = (
        [path for path in sessions_root.iterdir() if path.is_dir()]
        if sessions_root.exists()
        else []
    )
    assert session_dirs == []


async def test_single_upload_rejected_content_type_leaves_project_upload_dir_empty(
    client, test_project, test_user_token, monkeypatch, tmp_path
):
    monkeypatch.setattr(settings, "UPLOAD_DIR", str(tmp_path))

    await _upload_single(
        client, test_user_token, test_project.id, content_type=TOO_LONG_CONTENT_TYPE
    )

    project_dir = tmp_path / "projects" / str(test_project.id)
    assert _files_under(project_dir) == []


async def test_text_entry_create_rejects_label_longer_than_255(
    client, test_project, test_user_token
):
    response = await client.post(
        f"/api/projects/{test_project.id}/files/text",
        json={"label": "example-" + "a" * 260, "content": "https://example.com/dl"},
        headers=_auth(test_user_token),
    )

    assert response.status_code == 422
