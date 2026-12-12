"""#446: コピー元のガチャを消すと、コピーの「コピー元」の印を空にする（PostgreSQL の外部キーで 500 にしない）。"""
import pytest
from sqlalchemy import text


def H(token):
    return {"Authorization": f"Bearer {token}"}


@pytest.fixture
async def fk_on(db_session):
    """本番（PostgreSQL）と同じく外部キーを効かせる。SQLite の既定は効かない（試験の接続は 1 本だけ）。"""
    await db_session.commit()
    await db_session.execute(text("PRAGMA foreign_keys=ON"))
    assert await db_session.scalar(text("PRAGMA foreign_keys")) == 1
    yield
    await db_session.rollback()
    await db_session.execute(text("PRAGMA foreign_keys=OFF"))


async def _copy_pair(client, h):
    pid = (await client.post("/api/projects", json={"name": "P"}, headers=h)).json()["id"]
    a = (await client.post(f"/api/projects/{pid}/gacha-sets", json={"name": "A", "draw_mode": "repeatable"}, headers=h)).json()["id"]
    b = (await client.post(f"/api/projects/{pid}/gacha-sets/{a}/copy", json={"name": "B"}, headers=h)).json()
    assert b["source_set_id"] == a
    return pid, a, b["id"]


async def test_delete_source_clears_copy_mark(client, test_user_token, db_session):
    h = H(test_user_token)
    pid, a, b = await _copy_pair(client, h)
    r = await client.delete(f"/api/projects/{pid}/gacha-sets/{a}", headers=h)
    assert r.status_code in (200, 204), r.text
    got = await db_session.scalar(text("SELECT source_set_id FROM gacha_sets WHERE id = :b"), {"b": b})
    assert got is None
    r = await client.get(f"/api/projects/{pid}/gacha-sets/{b}", headers=h)
    assert r.status_code == 200 and r.json()["source_set_id"] is None


async def test_bulk_delete_source_clears_copy_mark(client, test_user_token, db_session):
    h = H(test_user_token)
    pid, a, b = await _copy_pair(client, h)
    r = await client.post(f"/api/projects/{pid}/gacha-sets/bulk", json={"ids": [a], "action": "delete"}, headers=h)
    assert r.status_code == 200, r.text
    assert a in r.json()["processed"]
    got = await db_session.scalar(text("SELECT source_set_id FROM gacha_sets WHERE id = :b"), {"b": b})
    assert got is None


async def test_delete_source_with_foreign_keys_on(fk_on, client, test_user_token):
    h = H(test_user_token)
    pid, a, b = await _copy_pair(client, h)
    r = await client.delete(f"/api/projects/{pid}/gacha-sets/{a}", headers=h)
    assert r.status_code in (200, 204), r.text
    assert (await client.get(f"/api/projects/{pid}/gacha-sets/{b}", headers=h)).status_code == 200
