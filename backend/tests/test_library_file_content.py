"""お品書き（B-5）: 自分のライブラリのファイルの中身を読む口。他の配信者・テキストは 404。"""
import os
import tempfile

from app.models.file import File


async def _file(db, owner_id, path, **kw):
    f = File(project_id=None, owner_id=owner_id, filename="a.png", original_name="a.png", file_path=path, file_size=4,
             mime_type="image/png", uploaded_by=owner_id, file_type=kw.get("file_type", "file"))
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
