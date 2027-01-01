"""
Tests for the chunked upload API (POST /files/uploads, PUT /uploads/{id}/chunks/{index},
GET /uploads/{id}, POST /uploads/{id}/complete, DELETE /uploads/{id}).
"""
import asyncio
import json
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest
from sqlalchemy import select

from app.config import settings
from app.models.file import File

# 2500 bytes → chunks of 1024 / 1024 / 452 with UPLOAD_CHUNK_BYTES=1024
CHUNK_SIZE = 1024
DATA = (bytes(range(256)) * 10)[:2500]
FILENAME = "sample.pdf"
CONTENT_TYPE = "application/pdf"


def _auth(token: str) -> dict:
    return {"Authorization": f"Bearer {token}"}


def _session_dir(upload_id: str) -> Path:
    return Path(settings.UPLOAD_DIR) / ".sessions" / upload_id


async def _start(client, token, project_id, *, filename=FILENAME, size=None,
                 content_type=CONTENT_TYPE, stock_quantity=None):
    """Create a chunked upload session and return the raw response."""
    body = {
        "filename": filename,
        "size": len(DATA) if size is None else size,
        "content_type": content_type,
        "stock_quantity": stock_quantity,
    }
    return await client.post(
        f"/api/projects/{project_id}/files/uploads",
        json=body,
        headers=_auth(token),
    )


async def _put_chunk(client, token, upload_id, index, data: bytes):
    return await client.put(
        f"/api/uploads/{upload_id}/chunks/{index}",
        content=data,
        headers=_auth(token),
    )


@pytest.fixture(autouse=True)
def chunked_upload_env(tmp_path, monkeypatch):
    """Point UPLOAD_DIR at a temp dir and use a small chunk size."""
    monkeypatch.setattr(settings, "UPLOAD_DIR", str(tmp_path))
    monkeypatch.setattr(settings, "UPLOAD_CHUNK_BYTES", CHUNK_SIZE)
    return tmp_path


class TestChunkedUpload:
    @pytest.mark.asyncio
    async def test_complete_out_of_order_success(
        self, client, db_session, test_project, test_user, test_user_token
    ):
        """3 chunks sent out of order assemble into the original bytes,
        the File record gets the right size/name/stock, and the session dir is gone."""
        resp = await _start(client, test_user_token, test_project.id, stock_quantity=5)
        assert resp.status_code == 201
        session = resp.json()
        assert session["chunk_size"] == CHUNK_SIZE
        assert session["total_chunks"] == 3
        assert session["received"] == []
        upload_id = session["upload_id"]

        for index in (2, 0, 1):  # out of order on purpose
            chunk = DATA[index * CHUNK_SIZE:(index + 1) * CHUNK_SIZE]
            resp = await _put_chunk(client, test_user_token, upload_id, index, chunk)
            assert resp.status_code == 204

        resp = await client.post(
            f"/api/uploads/{upload_id}/complete", headers=_auth(test_user_token)
        )
        assert resp.status_code == 201
        data = resp.json()
        assert data["original_name"] == FILENAME
        assert data["file_size"] == len(DATA)
        assert data["stock_quantity"] == 5

        # Assembled file on disk matches the original bytes
        saved = Path(settings.UPLOAD_DIR) / "projects" / str(test_project.id) / data["filename"]
        assert saved.read_bytes() == DATA

        # File record in the DB
        file_record = (
            await db_session.execute(select(File).where(File.id == data["id"]))
        ).scalar_one()
        assert file_record.file_size == len(DATA)
        assert file_record.original_name == FILENAME
        assert file_record.stock_quantity == 5
        assert file_record.uploaded_by == test_user.id

        assert not _session_dir(upload_id).exists()

    @pytest.mark.asyncio
    async def test_resend_same_chunk_is_idempotent(
        self, client, test_project, test_user_token
    ):
        """Resending an already-stored chunk succeeds and does not corrupt the result."""
        resp = await _start(client, test_user_token, test_project.id)
        assert resp.status_code == 201
        upload_id = resp.json()["upload_id"]

        chunk0 = DATA[0:CHUNK_SIZE]
        resp = await _put_chunk(client, test_user_token, upload_id, 0, chunk0)
        assert resp.status_code == 204
        # Resend the exact same chunk
        resp = await _put_chunk(client, test_user_token, upload_id, 0, chunk0)
        assert resp.status_code == 204

        for index in (1, 2):
            chunk = DATA[index * CHUNK_SIZE:(index + 1) * CHUNK_SIZE]
            resp = await _put_chunk(client, test_user_token, upload_id, index, chunk)
            assert resp.status_code == 204

        resp = await client.post(
            f"/api/uploads/{upload_id}/complete", headers=_auth(test_user_token)
        )
        assert resp.status_code == 201
        data = resp.json()
        saved = Path(settings.UPLOAD_DIR) / "projects" / str(test_project.id) / data["filename"]
        assert saved.read_bytes() == DATA

    @pytest.mark.asyncio
    async def test_get_status_lists_received_chunks(
        self, client, test_project, test_user_token
    ):
        """GET returns the received chunk indices while the upload is in progress."""
        resp = await _start(client, test_user_token, test_project.id)
        assert resp.status_code == 201
        upload_id = resp.json()["upload_id"]

        for index in (1, 0):
            chunk = DATA[index * CHUNK_SIZE:(index + 1) * CHUNK_SIZE]
            resp = await _put_chunk(client, test_user_token, upload_id, index, chunk)
            assert resp.status_code == 204

        resp = await client.get(
            f"/api/uploads/{upload_id}", headers=_auth(test_user_token)
        )
        assert resp.status_code == 200
        body = resp.json()
        assert body["upload_id"] == upload_id
        assert body["total_chunks"] == 3
        assert body["received"] == [0, 1]

    @pytest.mark.asyncio
    async def test_complete_with_missing_chunks_conflicts(
        self, client, test_project, test_user_token
    ):
        """Complete with chunks missing returns 409 listing the missing indices."""
        resp = await _start(client, test_user_token, test_project.id)
        upload_id = resp.json()["upload_id"]

        resp = await _put_chunk(client, test_user_token, upload_id, 0, DATA[0:CHUNK_SIZE])
        assert resp.status_code == 204

        resp = await client.post(
            f"/api/uploads/{upload_id}/complete", headers=_auth(test_user_token)
        )
        assert resp.status_code == 409
        detail = resp.json()["detail"]
        assert "1" in detail and "2" in detail

    @pytest.mark.asyncio
    async def test_chunk_length_and_index_validation(
        self, client, test_project, test_user_token
    ):
        """Too-long chunk → 413, too-short chunk → 400, out-of-range index → 400."""
        resp = await _start(client, test_user_token, test_project.id)
        upload_id = resp.json()["upload_id"]

        resp = await _put_chunk(client, test_user_token, upload_id, 0, b"x" * (CHUNK_SIZE * 2))
        assert resp.status_code == 413

        resp = await _put_chunk(client, test_user_token, upload_id, 0, b"x" * (CHUNK_SIZE // 2))
        assert resp.status_code == 400

        resp = await _put_chunk(client, test_user_token, upload_id, 3, b"x" * CHUNK_SIZE)
        assert resp.status_code == 400

    @pytest.mark.asyncio
    async def test_oversized_resend_rejected_by_content_length_keeps_data(
        self, client, test_project, test_user_token
    ):
        """A too-long resend rejected via the Content-Length pre-check writes
        nothing, so the previously received chunk stays marked and the
        assembled file is the original bytes."""
        resp = await _start(client, test_user_token, test_project.id)
        upload_id = resp.json()["upload_id"]

        for index in (0, 1, 2):
            chunk = DATA[index * CHUNK_SIZE:(index + 1) * CHUNK_SIZE]
            resp = await _put_chunk(client, test_user_token, upload_id, index, chunk)
            assert resp.status_code == 204

        # bytes body → httpx sets Content-Length → 413 before reading the stream
        resp = await _put_chunk(
            client, test_user_token, upload_id, 0, b"x" * (CHUNK_SIZE * 2)
        )
        assert resp.status_code == 413

        resp = await client.get(f"/api/uploads/{upload_id}", headers=_auth(test_user_token))
        assert resp.status_code == 200
        assert resp.json()["received"] == [0, 1, 2]

        resp = await client.post(
            f"/api/uploads/{upload_id}/complete", headers=_auth(test_user_token)
        )
        assert resp.status_code == 201
        data = resp.json()
        saved = Path(settings.UPLOAD_DIR) / "projects" / str(test_project.id) / data["filename"]
        assert saved.read_bytes() == DATA

    @pytest.mark.asyncio
    async def test_oversized_resend_detected_in_stream_clears_marker(
        self, client, test_project, test_user_token
    ):
        """Without Content-Length (chunked transfer), oversize is detected
        while streaming after partial writes, so the chunk's received marker
        is cleared: complete returns 409 until the chunk is resent correctly."""
        resp = await _start(client, test_user_token, test_project.id)
        upload_id = resp.json()["upload_id"]

        for index in (0, 1, 2):
            chunk = DATA[index * CHUNK_SIZE:(index + 1) * CHUNK_SIZE]
            resp = await _put_chunk(client, test_user_token, upload_id, index, chunk)
            assert resp.status_code == 204

        async def oversized_stream():
            payload = b"x" * (CHUNK_SIZE * 2)
            yield payload[:CHUNK_SIZE]
            yield payload[CHUNK_SIZE:]

        # async generator as content → chunked transfer, no Content-Length
        resp = await client.put(
            f"/api/uploads/{upload_id}/chunks/0",
            content=oversized_stream(),
            headers=_auth(test_user_token),
        )
        assert resp.status_code == 413

        resp = await client.get(f"/api/uploads/{upload_id}", headers=_auth(test_user_token))
        assert resp.status_code == 200
        assert 0 not in resp.json()["received"]

        resp = await client.post(
            f"/api/uploads/{upload_id}/complete", headers=_auth(test_user_token)
        )
        assert resp.status_code == 409
        assert "0" in resp.json()["detail"]

        # Resend chunk 0 correctly and the session completes
        resp = await _put_chunk(client, test_user_token, upload_id, 0, DATA[0:CHUNK_SIZE])
        assert resp.status_code == 204

        resp = await client.post(
            f"/api/uploads/{upload_id}/complete", headers=_auth(test_user_token)
        )
        assert resp.status_code == 201
        data = resp.json()
        saved = Path(settings.UPLOAD_DIR) / "projects" / str(test_project.id) / data["filename"]
        assert saved.read_bytes() == DATA

    @pytest.mark.asyncio
    async def test_other_user_session_operations_return_404(
        self, client, test_project, test_user_token, test_other_user_token
    ):
        """PUT/GET/complete/DELETE on someone else's session all return 404."""
        resp = await _start(client, test_user_token, test_project.id)
        upload_id = resp.json()["upload_id"]

        resp = await _put_chunk(
            client, test_other_user_token, upload_id, 0, DATA[0:CHUNK_SIZE]
        )
        assert resp.status_code == 404

        resp = await client.get(f"/api/uploads/{upload_id}", headers=_auth(test_other_user_token))
        assert resp.status_code == 404

        resp = await client.post(
            f"/api/uploads/{upload_id}/complete", headers=_auth(test_other_user_token)
        )
        assert resp.status_code == 404

        resp = await client.delete(
            f"/api/uploads/{upload_id}", headers=_auth(test_other_user_token)
        )
        assert resp.status_code == 404

        # The owner's session is untouched by the foreign attempts
        resp = await client.get(f"/api/uploads/{upload_id}", headers=_auth(test_user_token))
        assert resp.status_code == 200

    @pytest.mark.asyncio
    async def test_start_requires_project_owner(
        self, client, test_project, test_other_user_token
    ):
        """A user who does not own the project cannot create a session."""
        resp = await _start(client, test_other_user_token, test_project.id)
        assert resp.status_code == 403

    @pytest.mark.asyncio
    async def test_start_validation_rejections(
        self, client, db_session, test_project, test_user, test_user_token, monkeypatch
    ):
        """Disallowed extension → 400, size 0 → 400, over MAX_FILE_SIZE → 413,
        over storage quota → 413."""
        resp = await _start(client, test_user_token, test_project.id, filename="evil.exe")
        assert resp.status_code == 400

        resp = await _start(client, test_user_token, test_project.id, size=0)
        assert resp.status_code == 400

        monkeypatch.setattr(settings, "MAX_FILE_SIZE", 2048)
        resp = await _start(client, test_user_token, test_project.id, size=2500)
        assert resp.status_code == 413
        monkeypatch.undo()

        # 容量はプランの合計との大きい方なので、無料の合計も小さくして上限を越えさせる
        monkeypatch.setattr(settings, "DEFAULT_STORAGE_QUOTA_BYTES", 1024)
        test_user.storage_quota_bytes = 1024
        await db_session.commit()
        resp = await _start(client, test_user_token, test_project.id, size=2500)
        assert resp.status_code == 413

    @pytest.mark.asyncio
    async def test_malformed_upload_id_returns_not_found(
        self, client, test_project, test_user_token
    ):
        """A non-32-hex upload_id (including path traversal) never touches the
        filesystem and returns 404/422."""
        for bad_id in ("../x", "zzz", "0" * 31):
            resp = await client.get(f"/api/uploads/{bad_id}", headers=_auth(test_user_token))
            assert resp.status_code in (404, 422)
            resp = await _put_chunk(
                client, test_user_token, bad_id, 0, DATA[0:CHUNK_SIZE]
            )
            assert resp.status_code in (404, 422)

        # Nothing escaped the sessions root
        sessions_root = Path(settings.UPLOAD_DIR) / ".sessions"
        assert not (Path(settings.UPLOAD_DIR) / "x").exists()
        if sessions_root.exists():
            assert list(sessions_root.iterdir()) == []

    @pytest.mark.asyncio
    async def test_delete_aborts_session(
        self, client, test_project, test_user_token
    ):
        """DELETE removes the session; later chunk PUTs get 404."""
        resp = await _start(client, test_user_token, test_project.id)
        upload_id = resp.json()["upload_id"]

        resp = await _put_chunk(client, test_user_token, upload_id, 0, DATA[0:CHUNK_SIZE])
        assert resp.status_code == 204

        resp = await client.delete(f"/api/uploads/{upload_id}", headers=_auth(test_user_token))
        assert resp.status_code == 204
        assert not _session_dir(upload_id).exists()

        resp = await _put_chunk(
            client, test_user_token, upload_id, 1, DATA[CHUNK_SIZE:2 * CHUNK_SIZE]
        )
        assert resp.status_code == 404

    @pytest.mark.asyncio
    async def test_expired_session_cleaned_up_on_new_create(
        self, client, test_project, test_user_token
    ):
        """A session older than the TTL is removed when a new session is created."""
        resp = await _start(client, test_user_token, test_project.id)
        old_id = resp.json()["upload_id"]

        # Age the first session past the TTL (24h) in its meta.json
        meta_path = _session_dir(old_id) / "meta.json"
        meta = json.loads(meta_path.read_text(encoding="utf-8"))
        meta["created_at"] = (
            datetime.now(timezone.utc) - timedelta(seconds=settings.UPLOAD_SESSION_TTL_SECONDS + 3600)
        ).isoformat()
        meta_path.write_text(json.dumps(meta, ensure_ascii=False), encoding="utf-8")

        resp = await _start(client, test_user_token, test_project.id)
        assert resp.status_code == 201

        assert not _session_dir(old_id).exists()
        resp = await client.get(f"/api/uploads/{old_id}", headers=_auth(test_user_token))
        assert resp.status_code == 404

    @pytest.mark.asyncio
    async def test_pending_sessions_count_toward_quota_project_and_library(
        self, client, db_session, test_project, test_user, test_user_token, monkeypatch
    ):
        """Pending sessions reserve quota across library and project endpoints."""
        monkeypatch.setattr(settings, "DEFAULT_STORAGE_QUOTA_BYTES", 100_000)
        monkeypatch.setattr(settings, "UPLOAD_CHUNK_BYTES", 65_536)
        test_user.storage_quota_bytes = 100_000
        await db_session.commit()

        # Control: single session > quota returns 413
        resp = await client.post(
            "/api/files/uploads",
            json={"filename": "oversize.txt", "size": 120_000, "content_type": "text/plain"},
            headers=_auth(test_user_token),
        )
        assert resp.status_code == 413

        # First 60,000-byte pending session succeeds
        resp1 = await client.post(
            "/api/files/uploads",
            json={"filename": "marker-1.txt", "size": 60_000, "content_type": "text/plain"},
            headers=_auth(test_user_token),
        )
        assert resp1.status_code == 201
        upload_id_1 = resp1.json()["upload_id"]
        put_resp = await _put_chunk(client, test_user_token, upload_id_1, 0, b"A" * 60_000)
        assert put_resp.status_code == 204

        # Second 60,000-byte session would total 120,000 > 100,000 -> 413 on both endpoints
        resp2 = await client.post(
            "/api/files/uploads",
            json={"filename": "marker-2.txt", "size": 60_000, "content_type": "text/plain"},
            headers=_auth(test_user_token),
        )
        assert resp2.status_code == 413

        resp3 = await _start(
            client,
            test_user_token,
            test_project.id,
            filename="marker-3.txt",
            size=60_000,
            content_type="text/plain",
        )
        assert resp3.status_code == 413

        # A 40,000-byte session fits exactly within remaining quota (60,000 + 40,000 == 100,000)
        resp4 = await client.post(
            "/api/files/uploads",
            json={"filename": "marker-4.txt", "size": 40_000, "content_type": "text/plain"},
            headers=_auth(test_user_token),
        )
        assert resp4.status_code == 201
        put_resp4 = await _put_chunk(
            client, test_user_token, resp4.json()["upload_id"], 0, b"B" * 40_000
        )
        assert put_resp4.status_code == 204

        # Total bytes on disk across all .sessions/*/data.part stays within quota
        sessions_root = Path(settings.UPLOAD_DIR) / ".sessions"
        total_disk = sum(p.stat().st_size for p in sessions_root.glob("*/data.part"))
        assert total_disk == 100_000

    @pytest.mark.asyncio
    async def test_single_shot_upload_accounts_for_pending_chunked_bytes(
        self, client, db_session, test_project, test_user, test_user_token, monkeypatch
    ):
        """Single-shot upload enforces committed + pending_bytes + file_size <= quota."""
        monkeypatch.setattr(settings, "DEFAULT_STORAGE_QUOTA_BYTES", 100_000)
        test_user.storage_quota_bytes = 100_000
        await db_session.commit()

        resp = await _start(
            client,
            test_user_token,
            test_project.id,
            filename="pending.txt",
            size=60_000,
            content_type="text/plain",
        )
        assert resp.status_code == 201

        # 60,000 pending + 50,000 single-shot > 100,000 -> 413
        resp_over = await client.post(
            f"/api/projects/{test_project.id}/files/upload",
            files={"file": ("over.txt", b"x" * 50_000, "text/plain")},
            headers=_auth(test_user_token),
        )
        assert resp_over.status_code == 413

        # 60,000 pending + 40,000 single-shot == 100,000 -> 201
        resp_ok = await client.post(
            f"/api/projects/{test_project.id}/files/upload",
            files={"file": ("ok.txt", b"x" * 40_000, "text/plain")},
            headers=_auth(test_user_token),
        )
        assert resp_ok.status_code == 201

    @pytest.mark.asyncio
    async def test_concurrent_session_cap_returns_429_and_frees_on_abort_and_complete(
        self, client, test_project, test_user_token, monkeypatch
    ):
        """Exceeding MAX_CONCURRENT_UPLOAD_SESSIONS_PER_USER returns 429; abort/complete frees slots."""
        monkeypatch.setattr(settings, "MAX_CONCURRENT_UPLOAD_SESSIONS_PER_USER", 3)

        upload_ids = []
        for i in range(3):
            resp = await _start(
                client, test_user_token, test_project.id, filename=f"f{i}.pdf", size=100
            )
            assert resp.status_code == 201
            upload_ids.append(resp.json()["upload_id"])

        # 4th active session is rejected with 429
        resp_cap = await _start(
            client, test_user_token, test_project.id, filename="f3.pdf", size=100
        )
        assert resp_cap.status_code == 429

        # Aborting one session frees a slot
        del_resp = await client.delete(
            f"/api/uploads/{upload_ids[0]}", headers=_auth(test_user_token)
        )
        assert del_resp.status_code == 204

        resp_after_abort = await _start(
            client, test_user_token, test_project.id, filename="f4.pdf", size=100
        )
        assert resp_after_abort.status_code == 201
        new_id = resp_after_abort.json()["upload_id"]

        # Completing one session also frees a slot
        put_resp = await _put_chunk(client, test_user_token, new_id, 0, b"a" * 100)
        assert put_resp.status_code == 204
        complete_resp = await client.post(
            f"/api/uploads/{new_id}/complete", headers=_auth(test_user_token)
        )
        assert complete_resp.status_code == 201

        resp_after_complete = await _start(
            client, test_user_token, test_project.id, filename="f5.pdf", size=100
        )
        assert resp_after_complete.status_code == 201

    @pytest.mark.asyncio
    async def test_unlimited_quota_user_still_capped_by_concurrent_session_limit(
        self, client, db_session, test_project, test_user, test_user_token, monkeypatch
    ):
        """Users with storage_quota_bytes = None (unlimited) still hit the per-user session cap."""
        monkeypatch.setattr(settings, "MAX_CONCURRENT_UPLOAD_SESSIONS_PER_USER", 2)
        test_user.storage_quota_bytes = None
        await db_session.commit()

        for i in range(2):
            resp = await _start(
                client, test_user_token, test_project.id, filename=f"u{i}.pdf", size=100
            )
            assert resp.status_code == 201

        resp = await _start(
            client, test_user_token, test_project.id, filename="u2.pdf", size=100
        )
        assert resp.status_code == 429

    @pytest.mark.asyncio
    async def test_abort_frees_reserved_quota(
        self, client, db_session, test_project, test_user, test_user_token, monkeypatch
    ):
        """Aborting a pending session releases its reserved quota bytes."""
        monkeypatch.setattr(settings, "DEFAULT_STORAGE_QUOTA_BYTES", 100_000)
        test_user.storage_quota_bytes = 100_000
        await db_session.commit()

        resp1 = await _start(
            client, test_user_token, test_project.id, filename="a.txt", size=60_000, content_type="text/plain"
        )
        assert resp1.status_code == 201
        upload_id = resp1.json()["upload_id"]

        resp2 = await _start(
            client, test_user_token, test_project.id, filename="b.txt", size=60_000, content_type="text/plain"
        )
        assert resp2.status_code == 413

        del_resp = await client.delete(
            f"/api/uploads/{upload_id}", headers=_auth(test_user_token)
        )
        assert del_resp.status_code == 204

        resp3 = await _start(
            client, test_user_token, test_project.id, filename="c.txt", size=60_000, content_type="text/plain"
        )
        assert resp3.status_code == 201

    @pytest.mark.asyncio
    async def test_complete_at_exact_quota_does_not_double_count_self(
        self, client, db_session, test_project, test_user, test_user_token, monkeypatch
    ):
        """Completing a session whose size equals the remaining quota succeeds without double-counting."""
        monkeypatch.setattr(settings, "DEFAULT_STORAGE_QUOTA_BYTES", len(DATA))
        test_user.storage_quota_bytes = len(DATA)
        await db_session.commit()

        resp = await _start(client, test_user_token, test_project.id, size=len(DATA))
        assert resp.status_code == 201
        upload_id = resp.json()["upload_id"]

        for index in (0, 1, 2):
            chunk = DATA[index * CHUNK_SIZE:(index + 1) * CHUNK_SIZE]
            put_resp = await _put_chunk(client, test_user_token, upload_id, index, chunk)
            assert put_resp.status_code == 204

        complete_resp = await client.post(
            f"/api/uploads/{upload_id}/complete", headers=_auth(test_user_token)
        )
        assert complete_resp.status_code == 201
        assert complete_resp.json()["file_size"] == len(DATA)

    @pytest.mark.asyncio
    async def test_other_user_sessions_do_not_consume_quota_or_slots(
        self, client, db_session, test_project, test_user, test_user_token, test_other_user_token, monkeypatch
    ):
        """Pending sessions of another user do not count against this user's quota or cap."""
        monkeypatch.setattr(settings, "DEFAULT_STORAGE_QUOTA_BYTES", 100_000)
        monkeypatch.setattr(settings, "MAX_CONCURRENT_UPLOAD_SESSIONS_PER_USER", 1)
        test_user.storage_quota_bytes = 100_000
        await db_session.commit()

        other_resp = await client.post(
            "/api/files/uploads",
            json={"filename": "other.txt", "size": 60_000, "content_type": "text/plain"},
            headers=_auth(test_other_user_token),
        )
        assert other_resp.status_code == 201

        user_resp = await _start(
            client, test_user_token, test_project.id, filename="mine.txt", size=60_000, content_type="text/plain"
        )
        assert user_resp.status_code == 201

    @pytest.mark.asyncio
    async def test_concurrent_session_creation_respects_quota_and_cap(
        self, client, db_session, test_user, test_user_token, monkeypatch
    ):
        """Parallel session creation requests cannot race past quota or concurrency limits."""
        monkeypatch.setattr(settings, "DEFAULT_STORAGE_QUOTA_BYTES", 100_000)
        monkeypatch.setattr(settings, "MAX_CONCURRENT_UPLOAD_SESSIONS_PER_USER", 5)
        test_user.storage_quota_bytes = 100_000
        await db_session.commit()

        responses = await asyncio.gather(
            *(
                client.post(
                    "/api/files/uploads",
                    json={"filename": f"race-{i}.txt", "size": 60_000, "content_type": "text/plain"},
                    headers=_auth(test_user_token),
                )
                for i in range(4)
            )
        )
        statuses = sorted(r.status_code for r in responses)
        assert statuses == [201, 413, 413, 413]

        # Clean up the created session and test concurrency cap race
        created_id = next(r.json()["upload_id"] for r in responses if r.status_code == 201)
        await client.delete(f"/api/uploads/{created_id}", headers=_auth(test_user_token))

        monkeypatch.setattr(settings, "MAX_CONCURRENT_UPLOAD_SESSIONS_PER_USER", 2)
        cap_responses = await asyncio.gather(
            *(
                client.post(
                    "/api/files/uploads",
                    json={"filename": f"cap-{i}.txt", "size": 100, "content_type": "text/plain"},
                    headers=_auth(test_user_token),
                )
                for i in range(5)
            )
        )
        cap_statuses = sorted(r.status_code for r in cap_responses)
        assert cap_statuses == [201, 201, 429, 429, 429]
