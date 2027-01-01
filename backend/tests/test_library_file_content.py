"""お品書き（B-5）: 自分のライブラリのファイルの中身を読む口。他の配信者・テキストは 404。"""
import os
import tempfile
import urllib.parse

import pytest
from fastapi import HTTPException

from app.config import settings
from app.models.file import File
from app.services.file_upload import validate_file_name_and_type


async def _file(db, owner_id, path, **kw):
    f = File(
        project_id=None,
        owner_id=owner_id,
        filename=kw.get("filename", "a.png"),
        original_name=kw.get("original_name", "a.png"),
        file_path=path,
        file_size=kw.get("file_size", 4),
        mime_type=kw.get("mime_type", "image/png"),
        uploaded_by=owner_id,
        file_type=kw.get("file_type", "file"),
    )
    db.add(f); await db.commit(); await db.refresh(f)
    return f


async def test_owner_reads_content_others_404(client, db_session, test_user, test_user_token, test_other_user_token):
    fd, path = tempfile.mkstemp(dir=os.environ.get("TMPDIR"))
    os.write(fd, b"\x89PNG"); os.close(fd)
    try:
        f = await _file(db_session, test_user.id, path)
        r = await client.get(f"/api/files/{f.id}/content", headers={"Authorization": f"Bearer {test_user_token}"})
        assert r.status_code == 200 and r.content == b"\x89PNG" and r.headers["content-type"] == "image/png"
        r = await client.get(f"/api/files/{f.id}/content", headers={"Authorization": f"Bearer {test_other_user_token}"})
        assert r.status_code == 404
        t = await _file(db_session, test_user.id, "", file_type="text")
        r = await client.get(f"/api/files/{t.id}/content", headers={"Authorization": f"Bearer {test_user_token}"})
        assert r.status_code == 404
    finally:
        os.unlink(path)


async def test_chunked_svg_upload_served_as_sandboxed_attachment(
    client, test_user_token, tmp_path, monkeypatch
):
    """Inert .svg uploaded via chunked API is served as application/octet-stream with attachment and sandbox CSP."""
    monkeypatch.setattr(settings, "UPLOAD_DIR", str(tmp_path))
    auth = {"Authorization": f"Bearer {test_user_token}"}
    svg_bytes = b'<svg xmlns="http://www.w3.org/2000/svg"><text>marker</text></svg>'

    start_resp = await client.post(
        "/api/files/uploads",
        json={
            "filename": "marker.svg",
            "size": len(svg_bytes),
            "content_type": "image/svg+xml",
        },
        headers=auth,
    )
    assert start_resp.status_code == 201
    upload_id = start_resp.json()["upload_id"]

    chunk_resp = await client.put(
        f"/api/uploads/{upload_id}/chunks/0",
        content=svg_bytes,
        headers=auth,
    )
    assert chunk_resp.status_code == 204

    complete_resp = await client.post(f"/api/uploads/{upload_id}/complete", headers=auth)
    assert complete_resp.status_code == 201
    file_id = complete_resp.json()["id"]

    content_resp = await client.get(f"/api/files/{file_id}/content", headers=auth)
    assert content_resp.status_code == 200
    assert content_resp.content == svg_bytes

    ct = content_resp.headers.get("content-type", "")
    cd = content_resp.headers.get("content-disposition", "")
    csp = content_resp.headers.get("content-security-policy", "")

    assert ct.lower().split(";")[0].strip() == "application/octet-stream"
    assert "attachment" in cd.lower()
    assert "filename*=UTF-8''marker.svg" in cd
    assert csp == "default-src 'none'; sandbox"


@pytest.mark.parametrize(
    "content_type",
    [
        "text/html",
        "TEXT/HTML; charset=utf-8",
        "application/xhtml+xml",
        "text/javascript",
        "application/javascript",
    ],
)
async def test_chunked_upload_rejects_active_web_mime_types(
    client, test_user_token, tmp_path, monkeypatch, content_type
):
    """Spoofed active web MIME types under benign extensions like .txt are rejected on upload."""
    monkeypatch.setattr(settings, "UPLOAD_DIR", str(tmp_path))
    auth = {"Authorization": f"Bearer {test_user_token}"}

    resp = await client.post(
        "/api/files/uploads",
        json={
            "filename": "marker.txt",
            "size": 12,
            "content_type": content_type,
        },
        headers=auth,
    )
    assert resp.status_code == 400


@pytest.mark.parametrize(
    "content_type",
    [
        "text/html",
        "text/html; charset=utf-8",
        "application/xhtml+xml",
        "text/javascript",
        "application/javascript",
    ],
)
def test_validate_file_name_and_type_rejects_active_web_mime_types(content_type):
    """validate_file_name_and_type blocks active HTML/JS MIME types even with .txt extension."""
    with pytest.raises(HTTPException) as exc_info:
        validate_file_name_and_type("marker.txt", content_type)
    assert exc_info.value.status_code == 400


@pytest.mark.parametrize(
    "stored_mime",
    [
        "image/svg+xml",
        "text/html",
        "application/xhtml+xml",
        "application/xml",
        "text/xml",
        "text/javascript",
        None,
    ],
)
async def test_existing_active_mime_rows_neutralized_on_read(
    client, db_session, test_user, test_user_token, tmp_path, stored_mime
):
    """Existing DB rows with previously stored active MIME types are served safely."""
    file_path = tmp_path / "legacy_file.dat"
    file_path.write_bytes(b"inert-payload")

    f = await _file(
        db_session,
        test_user.id,
        str(file_path),
        filename="legacy_file.dat",
        original_name="legacy_file.dat",
        file_size=13,
        mime_type=stored_mime,
    )

    resp = await client.get(
        f"/api/files/{f.id}/content",
        headers={"Authorization": f"Bearer {test_user_token}"},
    )
    assert resp.status_code == 200
    assert resp.headers["content-type"].lower().split(";")[0].strip() == "application/octet-stream"
    assert "attachment" in resp.headers["content-disposition"].lower()
    assert resp.headers["content-security-policy"] == "default-src 'none'; sandbox"


@pytest.mark.parametrize(
    "raster_mime",
    [
        "image/png",
        "image/jpeg",
        "image/gif",
        "image/webp",
        "image/bmp",
    ],
)
async def test_safe_raster_images_keep_media_type_with_attachment_and_sandbox_csp(
    client, db_session, test_user, test_user_token, tmp_path, raster_mime
):
    """Safe raster image types retain their Content-Type while still enforcing attachment + sandbox CSP."""
    file_path = tmp_path / "prize.img"
    file_path.write_bytes(b"\x89PNG\r\n\x1a\n")
    jp_name = "景品イラスト.png"

    f = await _file(
        db_session,
        test_user.id,
        str(file_path),
        filename="prize.img",
        original_name=jp_name,
        file_size=8,
        mime_type=raster_mime,
    )

    resp = await client.get(
        f"/api/files/{f.id}/content",
        headers={"Authorization": f"Bearer {test_user_token}"},
    )
    assert resp.status_code == 200
    assert resp.headers["content-type"] == raster_mime
    expected_encoded = urllib.parse.quote(jp_name, safe="")
    assert resp.headers["content-disposition"] == f"attachment; filename*=UTF-8''{expected_encoded}"
    assert resp.headers["content-security-policy"] == "default-src 'none'; sandbox"


async def test_default_csp_preserved_on_other_routes(client):
    """SecurityHeadersMiddleware still sets the default CSP when a route does not provide one."""
    resp = await client.get("/api/health")
    assert resp.status_code == 200
    csp = resp.headers.get("content-security-policy", "")
    assert "default-src 'self'" in csp
    assert "frame-ancestors 'none'" in csp

