"""分割アップロードの容量すり抜け（#437）の受け入れ試験。

確かめる振る舞い:
- 途中のセッションの size を容量に数える（イベント経由・景品ライブラリ経由の両方）
- 1 人が同時に開けるセッション数に上限を付ける（両経路で同じ上限を共有）
- 上限で断ったセッションは置き場を残さない
- /complete が 413 のときはセッションの置き場を捨てる
- 容量の確かめは users の行を FOR UPDATE で固める

試験が前提にする入口:
- セッション数の上限は settings.UPLOAD_MAX_SESSIONS_PER_USER（既定値は問わない。
  上限を確かめる試験だけが 2 に上書きする）
- 上限を超えた作成は 429 Too Many Requests で断る
- 容量超過は既存どおり 413
"""
from pathlib import Path

import pytest
from sqlalchemy import event
from sqlalchemy.dialects import postgresql
from sqlalchemy.orm import Session

from app.config import settings
from app.models.file import File

CHUNK_SIZE = 1024
SIZE = 1024
DATA = b"x" * SIZE
FILENAME = "example-file.pdf"
CONTENT_TYPE = "application/pdf"


def _auth(token: str) -> dict:
    return {"Authorization": f"Bearer {token}"}


def _session_dir(upload_id: str) -> Path:
    return Path(settings.UPLOAD_DIR) / ".sessions" / upload_id


def _live_session_dirs() -> list[Path]:
    root = Path(settings.UPLOAD_DIR) / ".sessions"
    return sorted(p for p in root.iterdir() if p.is_dir()) if root.is_dir() else []


@pytest.fixture(autouse=True)
def upload_dir_env(tmp_path, monkeypatch):
    """置き場を一時ディレクトリにし、1 チャンクで送れる大きさにする。

    セッション数の上限は、上限を確かめる試験だけが 2 に上書きする。
    それ以外の試験が既定値に左右されないよう、ここでは十分大きくしておく。
    """
    monkeypatch.setattr(settings, "UPLOAD_DIR", str(tmp_path))
    monkeypatch.setattr(settings, "UPLOAD_CHUNK_BYTES", CHUNK_SIZE)
    monkeypatch.setitem(settings.__dict__, "UPLOAD_MAX_SESSIONS_PER_USER", 100)
    return tmp_path


async def _set_quota(monkeypatch, db_session, user, quota: int) -> None:
    """プランの合計と利用者の容量を同じ値にして、上限を quota バイトにする。"""
    monkeypatch.setattr(settings, "BILLING_ENABLED", False)
    monkeypatch.setattr(settings, "DEFAULT_STORAGE_QUOTA_BYTES", quota)
    user.storage_quota_bytes = quota
    await db_session.commit()


async def _start_project(client, token: str, project_id: int, size: int = SIZE):
    return await client.post(
        f"/api/projects/{project_id}/files/uploads",
        json={
            "filename": FILENAME,
            "size": size,
            "content_type": CONTENT_TYPE,
            "stock_quantity": None,
        },
        headers=_auth(token),
    )


async def _start_library(client, token: str, size: int = SIZE):
    return await client.post(
        "/api/files/uploads",
        json={
            "filename": FILENAME,
            "size": size,
            "content_type": CONTENT_TYPE,
            "stock_quantity": None,
        },
        headers=_auth(token),
    )


async def _send_all_chunks(client, token: str, upload_id: str) -> None:
    resp = await client.put(
        f"/api/uploads/{upload_id}/chunks/0", content=DATA, headers=_auth(token)
    )
    assert resp.status_code == 204, resp.text


async def _fill_quota_with_file(db_session, user, project_id: int, size: int) -> None:
    """容量を size バイトだけ使い切った File を 1 つ置く。"""
    db_session.add(
        File(
            owner_id=user.id,
            project_id=project_id,
            filename="example-stored.pdf",
            original_name="example-existing.pdf",
            file_path="/tmp/example-existing.pdf",
            file_size=size,
            uploaded_by=user.id,
            file_type="file",
        )
    )
    await db_session.commit()


@pytest.mark.asyncio
async def test_create_session_fourth_rejected_when_three_in_progress_fill_quota(
    client, db_session, test_project, test_user, test_user_token, monkeypatch
):
    """容量を 3 つ分にして 3 つ開くと、4 つ目は 413。"""
    await _set_quota(monkeypatch, db_session, test_user, 3 * SIZE)

    for _ in range(3):
        resp = await _start_project(client, test_user_token, test_project.id)
        assert resp.status_code == 201, resp.text

    resp = await _start_project(client, test_user_token, test_project.id)
    assert resp.status_code == 413


@pytest.mark.asyncio
async def test_create_session_rejected_over_cap_leaves_no_session_directory(
    client, db_session, test_project, test_user, test_user_token, monkeypatch
):
    """上限で断った作成は、置き場を残さない。"""
    await _set_quota(monkeypatch, db_session, test_user, 10 * SIZE)
    monkeypatch.setitem(settings.__dict__, "UPLOAD_MAX_SESSIONS_PER_USER", 2)

    for _ in range(2):
        resp = await _start_project(client, test_user_token, test_project.id)
        assert resp.status_code == 201, resp.text
    assert len(_live_session_dirs()) == 2

    resp = await _start_project(client, test_user_token, test_project.id)
    assert resp.status_code == 429
    assert len(_live_session_dirs()) == 2


@pytest.mark.asyncio
async def test_complete_quota_413_discards_session_directory(
    client, db_session, test_project, test_user, test_user_token, monkeypatch
):
    """/complete が 413 のとき、分割の置き場が消えている。"""
    await _set_quota(monkeypatch, db_session, test_user, SIZE)
    resp = await _start_project(client, test_user_token, test_project.id)
    assert resp.status_code == 201, resp.text
    upload_id = resp.json()["upload_id"]
    await _send_all_chunks(client, test_user_token, upload_id)

    # セッションを作った後に容量が埋まる
    await _fill_quota_with_file(db_session, test_user, test_project.id, SIZE)

    resp = await client.post(
        f"/api/uploads/{upload_id}/complete", headers=_auth(test_user_token)
    )
    assert resp.status_code == 413
    assert not _session_dir(upload_id).exists()


@pytest.mark.asyncio
async def test_complete_quota_413_session_no_longer_readable(
    client, db_session, test_project, test_user, test_user_token, monkeypatch
):
    """413 で捨てたセッションは、後から再開しようとしても 404。"""
    await _set_quota(monkeypatch, db_session, test_user, SIZE)
    resp = await _start_project(client, test_user_token, test_project.id)
    assert resp.status_code == 201, resp.text
    upload_id = resp.json()["upload_id"]
    await _send_all_chunks(client, test_user_token, upload_id)
    await _fill_quota_with_file(db_session, test_user, test_project.id, SIZE)

    resp = await client.post(
        f"/api/uploads/{upload_id}/complete", headers=_auth(test_user_token)
    )
    assert resp.status_code == 413

    resp = await client.get(
        f"/api/uploads/{upload_id}", headers=_auth(test_user_token)
    )
    assert resp.status_code == 404


@pytest.mark.asyncio
async def test_create_session_over_user_session_cap_rejected(
    client, db_session, test_project, test_user, test_user_token, monkeypatch
):
    """同時に開ける数は 2 つまでで、3 つ目は 429。"""
    await _set_quota(monkeypatch, db_session, test_user, 10 * SIZE)
    monkeypatch.setitem(settings.__dict__, "UPLOAD_MAX_SESSIONS_PER_USER", 2)

    for _ in range(2):
        resp = await _start_project(client, test_user_token, test_project.id)
        assert resp.status_code == 201, resp.text

    resp = await _start_project(client, test_user_token, test_project.id)
    assert resp.status_code == 429


@pytest.mark.asyncio
async def test_library_create_session_counts_in_progress_bytes(
    client, db_session, test_user, test_user_token, monkeypatch
):
    """景品ライブラリへ直接上げる経路でも、途中の分割を容量に数える。"""
    await _set_quota(monkeypatch, db_session, test_user, 3 * SIZE)

    for _ in range(3):
        resp = await _start_library(client, test_user_token)
        assert resp.status_code == 201, resp.text

    resp = await _start_library(client, test_user_token)
    assert resp.status_code == 413


@pytest.mark.asyncio
async def test_library_create_session_over_user_session_cap_rejected(
    client, db_session, test_user, test_user_token, monkeypatch
):
    """景品ライブラリの経路でも、同時に開ける数の上限を超えると 429。"""
    await _set_quota(monkeypatch, db_session, test_user, 10 * SIZE)
    monkeypatch.setitem(settings.__dict__, "UPLOAD_MAX_SESSIONS_PER_USER", 2)

    for _ in range(2):
        resp = await _start_library(client, test_user_token)
        assert resp.status_code == 201, resp.text

    resp = await _start_library(client, test_user_token)
    assert resp.status_code == 429


@pytest.mark.asyncio
async def test_session_cap_shared_between_project_and_library_uploads(
    client, db_session, test_project, test_user, test_user_token, monkeypatch
):
    """イベント経由と景品ライブラリ経由のセッションは、同じ人の上限を共有する。"""
    await _set_quota(monkeypatch, db_session, test_user, 10 * SIZE)
    monkeypatch.setitem(settings.__dict__, "UPLOAD_MAX_SESSIONS_PER_USER", 2)

    resp = await _start_project(client, test_user_token, test_project.id)
    assert resp.status_code == 201, resp.text
    resp = await _start_library(client, test_user_token)
    assert resp.status_code == 201, resp.text

    resp = await _start_library(client, test_user_token)
    assert resp.status_code == 429


@pytest.mark.asyncio
async def test_complete_quota_check_locks_user_row_for_update(
    client, db_session, test_project, test_user, test_user_token, monkeypatch
):
    """完了時の容量の確かめは、その人の users の行を FOR UPDATE で固める。"""
    await _set_quota(monkeypatch, db_session, test_user, 10 * SIZE)
    resp = await _start_project(client, test_user_token, test_project.id)
    assert resp.status_code == 201, resp.text
    upload_id = resp.json()["upload_id"]
    await _send_all_chunks(client, test_user_token, upload_id)

    sql = []
    grab = lambda state: sql.append(
        str(state.statement.compile(dialect=postgresql.dialect()))
    )
    event.listen(Session, "do_orm_execute", grab)
    try:
        resp = await client.post(
            f"/api/uploads/{upload_id}/complete", headers=_auth(test_user_token)
        )
        assert resp.status_code == 201, resp.text
    finally:
        event.remove(Session, "do_orm_execute", grab)

    row_lock = any(
        "FROM users" in statement and "FOR UPDATE" in statement
        for statement in sql
    )
    advisory_lock = any("advisory" in statement.lower() for statement in sql)
    assert row_lock or advisory_lock, sql

@pytest.mark.asyncio
async def test_single_upload_quota_includes_in_progress_session_bytes(
    client, db_session, test_project, test_user, test_user_token, monkeypatch
):
    """途中の分割 1 つ分も、通常のアップロードの容量の確かめに足される。"""
    await _set_quota(monkeypatch, db_session, test_user, 2 * SIZE)
    resp = await _start_project(client, test_user_token, test_project.id)
    assert resp.status_code == 201, resp.text

    # 途中の分割（SIZE）+ 通常 1 回目（SIZE）で容量ちょうど
    resp = await client.post(
        f"/api/projects/{test_project.id}/files/upload",
        files={"file": ("example-single.pdf", DATA, CONTENT_TYPE)},
        headers=_auth(test_user_token),
    )
    assert resp.status_code == 201, resp.text

    # 途中の分割（SIZE）+ 通常 2 回目（SIZE）で容量を超える
    resp = await client.post(
        f"/api/projects/{test_project.id}/files/upload",
        files={"file": ("example-single.pdf", DATA, CONTENT_TYPE)},
        headers=_auth(test_user_token),
    )
    assert resp.status_code == 413


@pytest.mark.asyncio
async def test_single_upload_quota_check_locks_user_row_for_update(
    client, db_session, test_project, test_user, test_user_token, monkeypatch
):
    """通常のアップロードの容量の確かめも、その人の users の行を FOR UPDATE で固める。"""
    await _set_quota(monkeypatch, db_session, test_user, 10 * SIZE)

    sql = []
    grab = lambda state: sql.append(
        str(state.statement.compile(dialect=postgresql.dialect()))
    )
    event.listen(Session, "do_orm_execute", grab)
    try:
        resp = await client.post(
            f"/api/projects/{test_project.id}/files/upload",
            files={"file": ("example-single.pdf", DATA, CONTENT_TYPE)},
            headers=_auth(test_user_token),
        )
        assert resp.status_code == 201, resp.text
    finally:
        event.remove(Session, "do_orm_execute", grab)

    row_lock = any(
        "FROM users" in statement and "FOR UPDATE" in statement
        for statement in sql
    )
    advisory_lock = any("advisory" in statement.lower() for statement in sql)
    assert row_lock or advisory_lock, sql
