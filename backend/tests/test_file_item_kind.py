"""景品ファイルの種類（B-7）: 上げた時の推定値が入る・配信者が直せる・知らない値は拒む・既存の行は空のまま。"""
import pytest
from sqlalchemy import select

from app.config import settings
from app.models.file import File

DATA = b"x" * 10


def _auth(token):
    return {"Authorization": f"Bearer {token}"}


@pytest.fixture(autouse=True)
def upload_dir(tmp_path, monkeypatch):
    monkeypatch.setattr(settings, "UPLOAD_DIR", str(tmp_path))


async def _upload(client, token, body_extra):
    body = {"filename": "ring.png", "size": len(DATA), "content_type": "image/png", **body_extra}
    s = await client.post("/api/files/uploads", json=body, headers=_auth(token))
    assert s.status_code == 201, s.text
    uid = s.json()["upload_id"]
    assert (await client.put(f"/api/uploads/{uid}/chunks/0", content=DATA, headers=_auth(token))).status_code == 204
    r = await client.post(f"/api/uploads/{uid}/complete", headers=_auth(token))
    assert r.status_code == 201, r.text
    return r.json()


@pytest.mark.asyncio
async def test_upload_keeps_kind_and_owner_can_change(client, db_session, test_user_token):
    f = await _upload(client, test_user_token, {"item_kind": "icon_ring"})
    assert f["item_kind"] == "icon_ring"
    r = await client.patch(f"/api/files/{f['id']}/kind", json={"item_kind": "wallpaper"}, headers=_auth(test_user_token))
    assert r.status_code == 200 and r.json()["item_kind"] == "wallpaper"
    r = await client.patch(f"/api/files/{f['id']}/kind", json={"item_kind": None}, headers=_auth(test_user_token))
    assert r.status_code == 200 and r.json()["item_kind"] is None
    row = (await db_session.execute(select(File).where(File.id == f["id"]))).scalar_one()
    await db_session.refresh(row)
    assert row.item_kind is None


@pytest.mark.asyncio
async def test_upload_without_kind_is_empty(client, test_user_token):
    f = await _upload(client, test_user_token, {})
    assert f["item_kind"] is None


@pytest.mark.asyncio
async def test_unknown_kind_rejected(client, test_user_token):
    f = await _upload(client, test_user_token, {})
    r = await client.patch(f"/api/files/{f['id']}/kind", json={"item_kind": "sticker"}, headers=_auth(test_user_token))
    assert r.status_code == 422
    s = await client.post("/api/files/uploads", json={"filename": "a.png", "size": 1, "item_kind": "x"}, headers=_auth(test_user_token))
    assert s.status_code == 422


@pytest.mark.asyncio
async def test_other_user_cannot_change_kind(client, test_user_token, test_other_user_token):
    f = await _upload(client, test_user_token, {})
    r = await client.patch(f"/api/files/{f['id']}/kind", json={"item_kind": "header"}, headers=_auth(test_other_user_token))
    assert r.status_code == 404


@pytest.mark.asyncio
async def test_project_route_changes_kind(client, test_project, test_file, test_user_token):
    r = await client.patch(f"/api/projects/{test_project.id}/files/{test_file.id}/kind", json={"item_kind": "header"}, headers=_auth(test_user_token))
    assert r.status_code == 200 and r.json()["item_kind"] == "header"
