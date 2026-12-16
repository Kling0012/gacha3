"""分割アップロードの容量クォータと同時完了の試験（issue #437）。

受け入れ条件:
- 容量を 3 つ分にして 3 つ開くと、4 つ目は 413。
- /complete が 413 の時、分割の置き場が消えている。
- 同時に完了しても容量を超えない。
"""
import asyncio
import json
from datetime import datetime, timezone
from pathlib import Path

import pytest
from fastapi import HTTPException
from sqlalchemy import func, select
from sqlalchemy.dialects import postgresql
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.config import settings
from app.models.file import File
from app.services.chunked_upload import complete_upload
from app.services.file_upload import upload_file

CHUNK_SIZE = 1024
SESSION_SIZE = 1024
FILENAME = "sample.pdf"
CONTENT_TYPE = "application/pdf"


def _auth(token: str) -> dict:
    return {"Authorization": f"Bearer {token}"}


async def _set_quota(monkeypatch, db_session, user, quota: int) -> None:
    """無料枠と個人の枠の両方を quota にする（大きい方が効くため）。"""
    monkeypatch.setattr(settings, "DEFAULT_STORAGE_QUOTA_BYTES", quota)
    user.storage_quota_bytes = quota
    await db_session.commit()


async def _create_session(client, token: str, size: int = SESSION_SIZE):
    return await client.post(
        "/api/files/uploads",
        json={"filename": FILENAME, "size": size, "content_type": CONTENT_TYPE},
        headers=_auth(token),
    )


async def _put_first_chunk(client, token: str, upload_id: str, data: bytes):
    return await client.put(
        f"/api/uploads/{upload_id}/chunks/0",
        content=data,
        headers=_auth(token),
    )


@pytest.fixture(autouse=True)
def upload_env(tmp_path, monkeypatch):
    monkeypatch.setattr(settings, "UPLOAD_DIR", str(tmp_path))
    monkeypatch.setattr(settings, "UPLOAD_CHUNK_BYTES", CHUNK_SIZE)
    return tmp_path


async def test_create_upload_session_counts_active_sessions_toward_quota(
    client, db_session, test_user, test_user_token, monkeypatch
):
    """容量 3 つ分で 3 つ開いてチャンクを送ると、4 つ目は 413。"""
    await _set_quota(monkeypatch, db_session, test_user, 3 * SESSION_SIZE)

    for _ in range(3):
        response = await _create_session(client, test_user_token)
        assert response.status_code == 201, response.text
        upload_id = response.json()["upload_id"]
        response = await _put_first_chunk(
            client, test_user_token, upload_id, b"x" * SESSION_SIZE
        )
        assert response.status_code == 204, response.text

    response = await _create_session(client, test_user_token)
    assert response.status_code == 413, response.text


async def test_create_upload_session_sums_active_session_sizes_not_count(
    client, db_session, test_user, test_user_token, monkeypatch
):
    """容量 2.5 分なら 2 つは開けるが、3 つ目は 413（個数ではなく size の合計）。"""
    await _set_quota(
        monkeypatch, db_session, test_user, 2 * SESSION_SIZE + SESSION_SIZE // 2
    )

    for _ in range(2):
        response = await _create_session(client, test_user_token)
        assert response.status_code == 201, response.text
        upload_id = response.json()["upload_id"]
        response = await _put_first_chunk(
            client, test_user_token, upload_id, b"x" * SESSION_SIZE
        )
        assert response.status_code == 204, response.text

    response = await _create_session(client, test_user_token)
    assert response.status_code == 413, response.text


async def test_complete_upload_rejected_by_quota_removes_session_directory(
    client, db_session, test_user, test_user_token, monkeypatch
):
    """/complete が容量超過で 413 を返したら、セッションの置き場を消す。"""
    await _set_quota(monkeypatch, db_session, test_user, 2 * SESSION_SIZE)
    response = await _create_session(client, test_user_token)
    assert response.status_code == 201, response.text
    upload_id = response.json()["upload_id"]
    response = await _put_first_chunk(
        client, test_user_token, upload_id, b"x" * SESSION_SIZE
    )
    assert response.status_code == 204, response.text

    await _set_quota(monkeypatch, db_session, test_user, SESSION_SIZE // 2)
    response = await client.post(
        f"/api/uploads/{upload_id}/complete", headers=_auth(test_user_token)
    )
    assert response.status_code == 413, response.text
    assert not (Path(settings.UPLOAD_DIR) / ".sessions" / upload_id).exists()


class _FakeUpload:
    """upload_file が使う最小の UploadFile。"""

    def __init__(self, data: bytes, filename: str):
        self._data = data
        self.filename = filename
        self.content_type = CONTENT_TYPE
        self._offset = 0

    async def read(self, size: int = -1) -> bytes:
        chunk = (
            self._data[self._offset:]
            if size < 0
            else self._data[self._offset:self._offset + size]
        )
        self._offset += len(chunk)
        return chunk


class _LockState:
    """PostgreSQL の行ロックを SQLite で疑似的に再現するための共有ロック。"""

    def __init__(self):
        self.lock = asyncio.Lock()


class _RowLockSession:
    """FOR UPDATE や advisory lock を含む SQL を実行する時だけロックを取る。

    SQLite は FOR UPDATE を無視するので、PostgreSQL と同じ直列化を試験で再現する。
    実装が asyncio.Lock などで自分で直列化する場合は、このラッパーは何もしない。
    """

    def __init__(self, session: AsyncSession, state: _LockState):
        self._session = session
        self._state = state
        self._held = False

    async def _acquire_if_lock(self, statement) -> None:
        if self._held:
            return
        try:
            sql = str(statement.compile(dialect=postgresql.dialect()))
        except Exception:
            return
        if ("FOR UPDATE" in sql and "FROM users" in sql) or "pg_advisory" in sql:
            await self._state.lock.acquire()
            self._held = True

    async def execute(self, statement, *args, **kwargs):
        await self._acquire_if_lock(statement)
        return await self._session.execute(statement, *args, **kwargs)

    async def scalar(self, statement, *args, **kwargs):
        result = await self.execute(statement, *args, **kwargs)
        return result.scalar()

    async def scalars(self, statement, *args, **kwargs):
        result = await self.execute(statement, *args, **kwargs)
        return result.scalars()

    def _release(self) -> None:
        if self._held:
            self._held = False
            self._state.lock.release()

    async def commit(self):
        try:
            await self._session.commit()
        finally:
            self._release()

    async def rollback(self):
        try:
            await self._session.rollback()
        finally:
            self._release()

    def __getattr__(self, name):
        return getattr(self._session, name)


def _write_session(upload_id: str, user_id: int, filename: str) -> dict:
    """complete_upload に渡すセッションを直接作る（作成時の枠を経由しない）。"""
    session_dir = Path(settings.UPLOAD_DIR) / ".sessions" / upload_id
    chunks_dir = session_dir / "chunks"
    chunks_dir.mkdir(parents=True)
    (session_dir / "data.part").write_bytes(b"x" * SESSION_SIZE)
    (chunks_dir / "0").touch()
    meta = {
        "project_id": None,
        "user_id": user_id,
        "filename": filename,
        "size": SESSION_SIZE,
        "content_type": CONTENT_TYPE,
        "stock_quantity": None,
        "item_kind": None,
        "chunk_size": CHUNK_SIZE,
        "total_chunks": 1,
        "created_at": datetime.now(timezone.utc).isoformat(),
        "upload_id": upload_id,
    }
    (session_dir / "meta.json").write_text(
        json.dumps(meta, ensure_ascii=False), encoding="utf-8"
    )
    return meta


async def test_concurrent_normal_uploads_do_not_exceed_quota(
    test_engine, test_user, db_session, monkeypatch
):
    """通常アップロードを同時に 2 つ送っても、容量 1 分しか入らない。"""
    await _set_quota(monkeypatch, db_session, test_user, SESSION_SIZE)
    factory = async_sessionmaker(test_engine, class_=AsyncSession, expire_on_commit=False)
    state = _LockState()

    async def upload(filename: str):
        async with factory() as session:
            wrapped = _RowLockSession(session, state)
            try:
                await upload_file(
                    wrapped,
                    None,
                    _FakeUpload(b"y" * SESSION_SIZE, filename),
                    test_user.id,
                    owner_id=test_user.id,
                )
                return "ok"
            except HTTPException as exc:
                return exc
            finally:
                await wrapped.rollback()

    results = await asyncio.gather(upload("a.pdf"), upload("b.pdf"))
    successes = [result for result in results if result == "ok"]
    rejections = [result for result in results if isinstance(result, HTTPException)]

    assert len(successes) == 1
    assert len(rejections) == 1
    assert rejections[0].status_code == 413
    async with factory() as session:
        total = await session.scalar(
            select(func.coalesce(func.sum(File.file_size), 0)).where(
                File.uploaded_by == test_user.id
            )
        )
    assert total == SESSION_SIZE


async def test_concurrent_chunked_completions_do_not_exceed_quota(
    test_engine, test_user, db_session, monkeypatch
):
    """分割の完了を同時に 2 つ行っても、容量 1 分を超えない。"""
    await _set_quota(monkeypatch, db_session, test_user, SESSION_SIZE)
    metas = [
        _write_session("a" * 32, test_user.id, "a.pdf"),
        _write_session("b" * 32, test_user.id, "b.pdf"),
    ]
    factory = async_sessionmaker(test_engine, class_=AsyncSession, expire_on_commit=False)
    state = _LockState()

    async def complete(meta: dict):
        async with factory() as session:
            wrapped = _RowLockSession(session, state)
            try:
                await complete_upload(wrapped, meta)
                return "ok"
            except HTTPException as exc:
                return exc
            finally:
                await wrapped.rollback()

    results = await asyncio.gather(complete(metas[0]), complete(metas[1]))
    successes = [result for result in results if result == "ok"]
    rejections = [result for result in results if isinstance(result, HTTPException)]

    assert len(successes) <= 1
    assert len(rejections) == 2 - len(successes)
    assert all(exc.status_code == 413 for exc in rejections)
    async with factory() as session:
        total = await session.scalar(
            select(func.coalesce(func.sum(File.file_size), 0)).where(
                File.uploaded_by == test_user.id
            )
        )
    assert total <= SESSION_SIZE
