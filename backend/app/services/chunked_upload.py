"""
Chunked upload sessions for large files.

Cloudflare のプロキシ（Free プラン）は 1 リクエストのボディが 100MB までの
ため、ファイルを UPLOAD_CHUNK_BYTES ずつのチャンクに分けて受け取り、
サーバー側で 1 つのファイルに組み立てる。

セッションは DB ではなく {UPLOAD_DIR}/.sessions/{upload_id}/ に持つ:
  - meta.json  : セッションの属性
  - data.part  : 組み立て中のファイル本体（チャンクを os.pwrite で書く）
  - chunks/{index} : 受信済みチャンクの印（空ファイル）
"""
import asyncio
import json
import logging
import os
import re
import shutil
import uuid
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import AsyncIterator, Dict, List, Optional, Tuple
from weakref import WeakKeyDictionary

from fastapi import HTTPException, status
from sqlalchemy.ext.asyncio import AsyncSession
from starlette.concurrency import run_in_threadpool

from app.config import settings
from app.models.file import File
from app.services.file_upload import (
    check_storage_quota,
    create_file_record,
    generate_filename,
    get_upload_path,
    get_owner_upload_path,
    validate_file_name_and_type,
)
from app.services.project import is_project_owner

logger = logging.getLogger(__name__)

# upload_id は uuid4 hex のみ受け付ける（パストラバーサル対策を兼ねる）
_UPLOAD_ID_RE = re.compile(r"^[0-9a-f]{32}$")

META_FILE = "meta.json"
DATA_FILE = "data.part"
CHUNKS_DIR = "chunks"

_SESSION_NOT_FOUND = "アップロードセッションが見つかりません"

# ユーザーごとのセッション作成・確定を直列化するロック（イベントループごとに分離）
_USER_UPLOAD_LOCKS: "WeakKeyDictionary[asyncio.AbstractEventLoop, Dict[int, asyncio.Lock]]" = (
    WeakKeyDictionary()
)


def get_user_upload_lock(user_id: int) -> asyncio.Lock:
    """現在のイベントループに紐づくユーザー単位のアップロードロックを返す。"""
    loop = asyncio.get_running_loop()
    locks = _USER_UPLOAD_LOCKS.setdefault(loop, {})
    lock = locks.get(user_id)
    if lock is None:
        lock = asyncio.Lock()
        locks[user_id] = lock
    return lock


def _sessions_root() -> Path:
    return Path(settings.UPLOAD_DIR) / ".sessions"


def _session_dir(upload_id: str) -> Path:
    return _sessions_root() / upload_id


def _parse_created_at(meta: Dict) -> Optional[datetime]:
    try:
        created_at = datetime.fromisoformat(meta["created_at"])
    except (KeyError, TypeError, ValueError):
        return None
    if created_at.tzinfo is None:
        created_at = created_at.replace(tzinfo=timezone.utc)
    return created_at


def _is_expired(created_at: datetime) -> bool:
    return datetime.now(timezone.utc) - created_at > timedelta(
        seconds=settings.UPLOAD_SESSION_TTL_SECONDS
    )


def discard_session(upload_id: str) -> None:
    """セッションのディレクトリを消す（中止・完了・期限切れで使う）。"""
    if not _UPLOAD_ID_RE.fullmatch(upload_id):
        return
    shutil.rmtree(_session_dir(upload_id), ignore_errors=True)


def cleanup_expired_sessions() -> int:
    """TTL を過ぎたセッションを掃除する（セッション作成時に呼ぶ。fail-soft）。"""
    removed = 0
    try:
        root = _sessions_root()
        if not root.is_dir():
            return 0
        for entry in root.iterdir():
            if not entry.is_dir():
                continue
            try:
                meta = json.loads((entry / META_FILE).read_text(encoding="utf-8"))
                created_at = (
                    _parse_created_at(meta) if isinstance(meta, dict) else None
                )
            except (OSError, ValueError):
                created_at = None
            if created_at is None:
                # meta.json が読めない場合はディレクトリの mtime で判断する
                created_at = datetime.fromtimestamp(
                    entry.stat().st_mtime, tz=timezone.utc
                )
            if _is_expired(created_at):
                shutil.rmtree(entry, ignore_errors=True)
                removed += 1
    except Exception:
        # 掃除の失敗がセッション作成を妨げないようにする
        logger.warning("chunked upload session cleanup failed", exc_info=True)
    return removed


def get_user_pending_upload_usage(
    user_id: int,
    exclude_upload_id: Optional[str] = None,
) -> Tuple[int, int]:
    """
    指定ユーザーの有効（期限切れでない）な進行中セッション数と予約済み合計バイト数を返す。
    走査中に見つけた期限切れセッションは合わせて削除する。
    """
    active_count = 0
    pending_bytes = 0
    root = _sessions_root()
    if not root.is_dir():
        return 0, 0

    for entry in root.iterdir():
        if not entry.is_dir():
            continue
        meta: Optional[Dict] = None
        created_at: Optional[datetime] = None
        try:
            parsed = json.loads((entry / META_FILE).read_text(encoding="utf-8"))
            if isinstance(parsed, dict):
                meta = parsed
                created_at = _parse_created_at(meta)
        except (OSError, ValueError):
            meta = None
            created_at = None

        if created_at is None:
            try:
                created_at = datetime.fromtimestamp(
                    entry.stat().st_mtime, tz=timezone.utc
                )
            except OSError:
                continue

        if _is_expired(created_at):
            shutil.rmtree(entry, ignore_errors=True)
            continue

        if meta is None or meta.get("user_id") != user_id:
            continue
        if exclude_upload_id is not None and entry.name == exclude_upload_id:
            continue

        active_count += 1
        size = meta.get("size", 0)
        if isinstance(size, int) and not isinstance(size, bool) and size > 0:
            pending_bytes += size

    return active_count, pending_bytes


def get_user_pending_upload_bytes(
    user_id: int,
    exclude_upload_id: Optional[str] = None,
) -> int:
    """指定ユーザーの進行中チャンクアップロード予約バイト数合計を返す。"""
    _, pending_bytes = get_user_pending_upload_usage(
        user_id, exclude_upload_id=exclude_upload_id
    )
    return pending_bytes


async def create_upload_session(
    db: AsyncSession,
    project_id: Optional[int],
    user_id: int,
    filename: str,
    size: int,
    content_type: Optional[str],
    stock_quantity: Optional[int],
    item_kind: Optional[str] = None,
) -> Dict:
    """
    チャンクアップロードのセッションを作成し、初期状態を返す。
    検証の規則（拡張子・危険MIME・サイズ上限・容量）は単発アップロードと同じ。
    """
    validate_file_name_and_type(filename, content_type)

    if size < 1:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="ファイルサイズは 1 バイト以上を指定してください",
        )
    if size > settings.MAX_FILE_SIZE:
        raise HTTPException(
            status_code=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
            detail=f"ファイルサイズが大きすぎます（最大 {settings.MAX_FILE_SIZE // 1024 // 1024}MB）",
        )

    async with get_user_upload_lock(user_id):
        active_count, pending_bytes = get_user_pending_upload_usage(user_id)
        if active_count >= settings.MAX_CONCURRENT_UPLOAD_SESSIONS_PER_USER:
            raise HTTPException(
                status_code=status.HTTP_429_TOO_MANY_REQUESTS,
                detail=(
                    f"同時に進行できるアップロードセッション数の上限"
                    f"（{settings.MAX_CONCURRENT_UPLOAD_SESSIONS_PER_USER}件）に達しています"
                ),
            )

        # この時点で容量上限を超えるなら拒否する（complete でも再確認する）
        await check_storage_quota(db, user_id, size, pending_bytes=pending_bytes)

        chunk_size = settings.UPLOAD_CHUNK_BYTES
        total_chunks = (size + chunk_size - 1) // chunk_size

        upload_id = uuid.uuid4().hex
        session_dir = _session_dir(upload_id)
        session_dir.mkdir(parents=True, exist_ok=True)
        (session_dir / CHUNKS_DIR).mkdir(exist_ok=True)

        meta = {
            "project_id": project_id,
            "user_id": user_id,
            "filename": filename,
            "size": size,
            "content_type": content_type,
            "stock_quantity": stock_quantity,
            "item_kind": item_kind,
            "chunk_size": chunk_size,
            "total_chunks": total_chunks,
            "created_at": datetime.now(timezone.utc).isoformat(),
        }
        (session_dir / META_FILE).write_text(
            json.dumps(meta, ensure_ascii=False), encoding="utf-8"
        )

        # 書き込み先を先に用意する（チャンクは os.pwrite でこのファイルへ書く）
        (session_dir / DATA_FILE).touch()

    return {
        "upload_id": upload_id,
        "chunk_size": chunk_size,
        "total_chunks": total_chunks,
        "received": [],
    }


async def get_upload_session(upload_id: str, user_id: int) -> Dict:
    """
    セッションを取得する。存在しない・期限切れ・作成者以外は 404
    （セッションの存在を外部に漏らさない）。
    """
    if not _UPLOAD_ID_RE.fullmatch(upload_id):
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=_SESSION_NOT_FOUND)

    meta_path = _session_dir(upload_id) / META_FILE
    try:
        meta = json.loads(meta_path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=_SESSION_NOT_FOUND)
    if not isinstance(meta, dict) or meta.get("user_id") != user_id:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=_SESSION_NOT_FOUND)

    created_at = _parse_created_at(meta)
    if created_at is None or _is_expired(created_at):
        discard_session(upload_id)
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=_SESSION_NOT_FOUND)

    meta["upload_id"] = upload_id
    return meta


def list_received_chunks(meta: Dict) -> List[int]:
    """受信済みチャンク番号を昇順で返す。"""
    chunks_dir = _session_dir(meta["upload_id"]) / CHUNKS_DIR
    received = []
    try:
        for entry in chunks_dir.iterdir():
            if entry.name.isascii() and entry.name.isdigit():
                received.append(int(entry.name))
    except OSError:
        return []
    return sorted(received)


def _expected_chunk_length(meta: Dict, index: int) -> int:
    """チャンクの期待バイト数（最後だけ残りサイズ）。"""
    if index == meta["total_chunks"] - 1:
        return meta["size"] - meta["chunk_size"] * index
    return meta["chunk_size"]


def _pwrite_all(fd: int, data: bytes, offset: int) -> None:
    """os.pwrite で data を offset に全量書く（部分書き込みも続きから書く）。"""
    view = memoryview(data)
    while view:
        written = os.pwrite(fd, view, offset)
        if written <= 0:
            raise OSError("os.pwrite wrote no bytes")
        view = view[written:]
        offset += written


async def write_chunk(
    meta: Dict,
    index: int,
    stream: AsyncIterator[bytes],
    content_length: Optional[int] = None,
) -> None:
    """
    チャンクを data.part のオフセット index*chunk_size に書き込む。
    読みながら長さを検証し、超えたら 413、足りなければ 400。
    同じ index の再送は上書きで成功する（冪等）。
    Content-Length が分かる場合は読む前に拒否できる。
    """
    if index < 0 or index >= meta["total_chunks"]:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"チャンク番号は 0〜{meta['total_chunks'] - 1} の範囲で指定してください",
        )

    expected = _expected_chunk_length(meta, index)
    if content_length is not None:
        if content_length > expected:
            raise HTTPException(
                status_code=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
                detail=f"チャンクサイズが大きすぎます（期待 {expected} バイト、Content-Length {content_length} バイト）",
            )
        if content_length < expected:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"チャンクサイズが足りません（期待 {expected} バイト、Content-Length {content_length} バイト）",
            )

    offset = index * meta["chunk_size"]
    data_path = _session_dir(meta["upload_id"]) / DATA_FILE
    marker_path = _session_dir(meta["upload_id"]) / CHUNKS_DIR / str(index)

    try:
        fd = os.open(data_path, os.O_WRONLY | os.O_CREAT, 0o644)
        try:
            received = 0
            async for block in stream:
                if not block:
                    continue
                received += len(block)
                if received > expected:
                    raise HTTPException(
                        status_code=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
                        detail=f"チャンクサイズが大きすぎます（期待 {expected} バイト）",
                    )
                await run_in_threadpool(
                    _pwrite_all, fd, block, offset + received - len(block)
                )
            if received < expected:
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail=f"チャンクサイズが足りません（期待 {expected} バイト、受信 {received} バイト）",
                )
        finally:
            os.close(fd)
    except Exception:
        # 失敗したチャンクの印は無効化する。部分書き込みが残っていても、
        # 印がなければ complete は拒否し、クライアントの再送で上書きされる
        marker_path.unlink(missing_ok=True)
        raise

    # 書き終えてから受信済みの印を付ける
    marker_path.touch()


async def complete_upload(db: AsyncSession, meta: Dict) -> File:
    """全チャンクがそろったセッションを project のアップロード先へ確定する。"""
    session_dir = _session_dir(meta["upload_id"])
    chunks_dir = session_dir / CHUNKS_DIR
    data_path = session_dir / DATA_FILE

    missing = [
        i for i in range(meta["total_chunks"])
        if not (chunks_dir / str(i)).exists()
    ]
    if missing:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"未受信のチャンクがあります: {missing}",
        )
    try:
        actual_size = data_path.stat().st_size
    except OSError:
        actual_size = -1
    if actual_size != meta["size"]:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=(
                f"データサイズが一致しません"
                f"（期待 {meta['size']} バイト、実際 {actual_size} バイト）"
            ),
        )

    # 作成後に状況が変わっている場合があるので権限と容量を再確認する
    # project_id が無いのは景品ライブラリへ直接上げたとき（持ち主は上げた本人）
    if meta["project_id"] is not None and not await is_project_owner(db, meta["user_id"], meta["project_id"]):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="この操作にはイベント管理者権限が必要です",
        )
    async with get_user_upload_lock(meta["user_id"]):
        await check_storage_quota(
            db,
            meta["user_id"],
            meta["size"],
            exclude_upload_id=meta["upload_id"],
        )

        # 同じボリューム内へ rename し、既存と同じ項目で File レコードを作る
        dest_dir = get_upload_path(meta["project_id"]) if meta["project_id"] is not None else get_owner_upload_path(meta["user_id"])
        dest_path = dest_dir / generate_filename(meta["filename"])
        os.replace(data_path, dest_path)

        try:
            file_record = await create_file_record(
                db=db,
                project_id=meta["project_id"],
                filename=dest_path.name,
                original_name=meta["filename"],
                file_path=str(dest_path),
                file_size=meta["size"],
                mime_type=meta["content_type"],
                user_id=meta["user_id"],
                stock_quantity=meta["stock_quantity"],
                item_kind=meta.get("item_kind"),  # 配備の前に始まったセッションには無い
                owner_id=meta["user_id"] if meta["project_id"] is None else None,
            )
        except Exception:
            # DB書き込みに失敗したらファイルをセッションへ戻す（戻せなければ削除）
            try:
                os.replace(dest_path, data_path)
            except OSError:
                dest_path.unlink(missing_ok=True)
            raise

        # 成功したらセッションを消す
        shutil.rmtree(session_dir, ignore_errors=True)
        return file_record
