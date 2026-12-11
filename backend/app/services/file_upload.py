"""
File service for file upload and management.
"""
import json
import logging
import uuid
from datetime import datetime, timedelta, timezone
from pathlib import Path

import aiofiles
from starlette.concurrency import run_in_threadpool
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, func, case, or_, update
from typing import Optional, List
from fastapi import HTTPException, status, UploadFile

from app.config import settings
from app.models.file import File
from app.models.user import User

logger = logging.getLogger(__name__)

# Chunk size for streaming uploads to disk (1MB).
UPLOAD_CHUNK_SIZE = 1024 * 1024


def in_library_of(project_id: int):
    """そのイベントの配信者の景品ライブラリにある File（景品ファイルは配信者の持ち物、2026-11-22）。"""
    from app.models.project import Project
    return File.owner_id == select(Project.created_by).where(Project.id == project_id).scalar_subquery()


def get_owner_upload_path(owner_id: int) -> Path:
    """イベントを選ばずに景品ライブラリへ上げたファイルの置き場。"""
    upload_dir = Path(settings.UPLOAD_DIR) / "owners" / str(owner_id)
    upload_dir.mkdir(parents=True, exist_ok=True)
    return upload_dir


def get_upload_path(project_id: int) -> Path:
    """Get the upload directory path for a project."""
    upload_dir = Path(settings.UPLOAD_DIR) / "projects" / str(project_id)
    upload_dir.mkdir(parents=True, exist_ok=True)
    return upload_dir


def generate_filename(original_name: str) -> str:
    """Generate a unique filename while preserving extension."""
    ext = Path(original_name).suffix
    return f"{uuid.uuid4()}{ext}"


def validate_file(file: UploadFile) -> None:
    """Validate uploaded file."""
    validate_file_name_and_type(file.filename, file.content_type)


def validate_file_name_and_type(filename: Optional[str], content_type: Optional[str]) -> None:
    """Validate a filename extension and Content-Type (shared by single and chunked uploads)."""
    if not filename:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="ファイル名がありません"
        )

    # Check extension
    ext = Path(filename).suffix.lstrip('.').lower()
    if ext not in settings.ALLOWED_EXTENSIONS:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"許可されていないファイル形式です。許可: {', '.join(settings.ALLOWED_EXTENSIONS)}"
        )

    # Check Content-Type against dangerous types
    if content_type:
        _DANGEROUS_MIME_TYPES = {
            "application/x-msdownload", "application/x-msdos-program",
            "application/x-executable", "application/x-sh",
            "application/x-bat", "application/x-csh",
            "text/x-php", "application/x-httpd-php",
            "application/java-archive", "application/x-apple-diskimage",
        }
        normalized = content_type.lower().split(";")[0].strip()
        if normalized in _DANGEROUS_MIME_TYPES:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="危険なファイル形式はアップロードできません"
            )


def _parse_session_created_at(meta: dict) -> Optional[datetime]:
    try:
        created_at = datetime.fromisoformat(meta["created_at"])
    except (KeyError, TypeError, ValueError):
        return None
    if created_at.tzinfo is None:
        created_at = created_at.replace(tzinfo=timezone.utc)
    return created_at


def live_upload_sessions(user_id: int, exclude_upload_ids: tuple = ()) -> List[dict]:
    """その人が今開いている（期限切れでない）分割アップロードのセッション。

    途中の data.part も容量に数えるため、置き場の meta.json を読む（#437）。
    読めないセッションは数えない（容量の確かめを妨げない）。
    """
    root = Path(settings.UPLOAD_DIR) / ".sessions"
    if not root.is_dir():
        return []
    sessions: List[dict] = []
    ttl = timedelta(seconds=settings.UPLOAD_SESSION_TTL_SECONDS)
    now = datetime.now(timezone.utc)
    for entry in root.iterdir():
        if not entry.is_dir() or entry.name in exclude_upload_ids:
            continue
        try:
            meta = json.loads((entry / "meta.json").read_text(encoding="utf-8"))
        except (OSError, ValueError):
            continue
        if not isinstance(meta, dict) or meta.get("user_id") != user_id:
            continue
        created_at = _parse_session_created_at(meta)
        if created_at is None or now - created_at > ttl:
            continue
        size = meta.get("size")
        if not isinstance(size, int) or size < 0:
            continue
        sessions.append({"upload_id": entry.name, "size": size})
    return sessions


async def check_storage_quota(
    db: AsyncSession,
    user_id: int,
    file_size: int,
    exclude_upload_ids: tuple = (),
    max_sessions: Optional[int] = None,
) -> None:
    """
    Raise 413 if adding file_size bytes would exceed the user's storage quota.
    Text entries (file_size=0) are not counted against the quota.
    途中の分割アップロードの size も数える（#437）。同じ人の行を FOR UPDATE で
    固め、確かめてから足すまでを直列にする（advisory lock でもよいが行ロックで足りる）。
    同時に開けるセッション数の上限も、同じ行ロックの中で確かめる（並列作成で
    上限を超えないようにする）。
    """
    user_result = await db.execute(
        select(User).where(User.id == user_id).with_for_update()
    )
    user = user_result.scalar_one_or_none()
    # プランの合計の容量（entitlements.quota_for。BILLING_ENABLED が false なら無料の合計）
    from app.services.entitlements import effective_quota
    quota = await effective_quota(db, user) if user else None
    # .sessions の読み取りは同期 I/O なので、イベントループを止めないよう別スレッドで行う
    sessions = (
        await run_in_threadpool(live_upload_sessions, user_id, exclude_upload_ids)
        if user
        else []
    )
    if max_sessions is not None and len(sessions) >= max_sessions:
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail=f"同時に開ける分割アップロードは {max_sessions} 件までです",
        )
    if user and quota is not None:
        # テキストエントリー(file_size=0)はクォータ対象外なので実際のファイルのみ集計
        current_usage = await db.scalar(
            select(func.coalesce(func.sum(File.file_size), 0)).where(
                File.uploaded_by == user_id,
                File.file_type == 'file'
            )
        ) or 0
        in_progress = sum(s["size"] for s in sessions)
        if current_usage + in_progress + file_size > quota:
            remaining = max(0, quota - current_usage - in_progress)
            raise HTTPException(
                status_code=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
                detail=(
                    f"ストレージ容量の上限に達しています。"
                    f"残り {remaining / 1024 / 1024:.1f}MB / "
                    f"アップロードファイル: {file_size / 1024 / 1024:.1f}MB"
                )
            )


async def create_file_record(
    db: AsyncSession,
    project_id: Optional[int],
    filename: str,
    original_name: str,
    file_path: str,
    file_size: int,
    mime_type: Optional[str],
    user_id: int,
    stock_quantity: Optional[int] = None,
    owner_id: Optional[int] = None,
    item_kind: Optional[str] = None,
) -> File:
    """Create and commit a File record for an uploaded file."""
    file_record = File(
        owner_id=owner_id,
        project_id=project_id,
        filename=filename,
        original_name=original_name,
        file_path=file_path,
        file_size=file_size,
        mime_type=mime_type,
        uploaded_by=user_id,
        file_type='file',
        stock_quantity=stock_quantity,
        item_kind=item_kind,
    )

    db.add(file_record)
    await db.commit()
    await db.refresh(file_record)

    return file_record


async def upload_file(
    db: AsyncSession,
    project_id: Optional[int],
    file: UploadFile,
    user_id: int,
    stock_quantity: Optional[int] = None,
    owner_id: Optional[int] = None,
) -> File:
    """
    Upload a file to a project.

    Args:
        db: Database session
        project_id: Project ID
        file: Uploaded file
        user_id: User ID uploading the file

    Returns:
        Created File instance
    """
    validate_file(file)

    # Generate unique filename
    filename = generate_filename(file.filename)
    upload_dir = get_upload_path(project_id) if project_id is not None else get_owner_upload_path(owner_id)
    file_path = upload_dir / filename

    # Stream the file to disk in chunks, enforcing the size limit while
    # reading so oversized uploads never buffer fully in memory.
    file_size = 0
    try:
        async with aiofiles.open(file_path, 'wb') as f:
            while True:
                chunk = await file.read(UPLOAD_CHUNK_SIZE)
                if not chunk:
                    break
                file_size += len(chunk)
                if file_size > settings.MAX_FILE_SIZE:
                    raise HTTPException(
                        status_code=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
                        detail=f"ファイルサイズが大きすぎます（最大 {settings.MAX_FILE_SIZE // 1024 // 1024}MB）"
                    )
                await f.write(chunk)

        # Check storage quota for the user
        await check_storage_quota(db, user_id, file_size)
    except HTTPException:
        # 拒否されたアップロードの中途ファイルは残さない
        file_path.unlink(missing_ok=True)
        raise

    # Create database record
    file_record = await create_file_record(
        db=db,
        project_id=project_id,
        filename=filename,
        original_name=file.filename,
        file_path=str(file_path),
        file_size=file_size,
        mime_type=file.content_type,
        user_id=user_id,
        stock_quantity=stock_quantity,
        owner_id=owner_id,
    )

    return file_record


async def create_text_entry(
    db: AsyncSession,
    project_id: Optional[int],
    label: str,
    content: str,
    user_id: int,
    stock_quantity: Optional[int] = None,
    owner_id: Optional[int] = None,
) -> File:
    """
    Create a text entry (e.g. external DL link) as a prize instead of an uploaded file.
    Text entries do NOT count against the storage quota.
    """
    if not label.strip():
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="ラベルを入力してください"
        )
    if not content.strip():
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="テキスト内容を入力してください"
        )

    file_record = File(
        owner_id=owner_id,
        project_id=project_id,
        filename='text_entry',
        original_name=label.strip(),
        file_path='',
        file_size=0,
        mime_type='text/plain',
        uploaded_by=user_id,
        file_type='text',
        text_content=content.strip(),
        stock_quantity=stock_quantity,
    )

    db.add(file_record)
    await db.commit()
    await db.refresh(file_record)

    return file_record


async def get_project_files(
    db: AsyncSession,
    project_id: Optional[int],
    search: Optional[str] = None,
    file_type: Optional[str] = None,
    media: Optional[str] = None,
    stock_status: str = "all",
    sort_by: str = "created_at",
    sort_order: str = "desc",
    page: int = 1,
    page_size: int = 50,
    owner_id: Optional[int] = None,
) -> tuple[List[File], int, dict[str, int]]:
    """景品ライブラリ（配信者の全部の景品ファイル）を、絞り込み・並べ替え・まとめの数つきで返す。

    project_id を渡すとそのイベントの配信者のライブラリ、owner_id を渡すとその配信者のライブラリ。
    """
    owned = in_library_of(project_id) if owner_id is None else File.owner_id == owner_id
    filters = [owned]

    trimmed_search = search.strip() if search else None
    if trimmed_search:
        search_term = f"%{trimmed_search}%"
        filters.append(
            or_(
                File.original_name.ilike(search_term),
                File.text_content.ilike(search_term),
            )
        )

    if file_type in {"file", "text"}:
        filters.append(File.file_type == file_type)
    if media == "image":
        filters.append(File.mime_type.ilike("image/%"))
    elif media == "video":
        filters.append(File.mime_type.ilike("video/%"))
    elif media == "audio":
        filters.append(File.mime_type.ilike("audio/%"))
    elif media == "other":
        filters.append(File.mime_type.notlike("image/%"))
        filters.append(File.mime_type.notlike("video/%"))
        filters.append(File.mime_type.notlike("audio/%"))

    if stock_status == "unlimited":
        filters.append(File.stock_quantity.is_(None))
    elif stock_status == "finite":
        filters.append(File.stock_quantity.is_not(None))
        filters.append(File.stock_quantity > 0)
    elif stock_status == "out_of_stock":
        filters.append(File.stock_quantity == 0)

    total = await db.scalar(
        select(func.count(File.id)).where(*filters)
    ) or 0

    summary_row = (
        await db.execute(
            select(
                func.count(File.id),
                func.coalesce(func.sum(case((File.file_type == "file", 1), else_=0)), 0),
                func.coalesce(func.sum(case((File.file_type == "text", 1), else_=0)), 0),
                func.coalesce(func.sum(File.file_size), 0),
                func.coalesce(func.sum(case((File.stock_quantity.is_(None), 1), else_=0)), 0),
                func.coalesce(func.sum(case((File.stock_quantity == 0, 1), else_=0)), 0),
            )
            .where(owned)
        )
    ).one()

    sort_columns = {
        "created_at": File.created_at,
        "original_name": func.lower(File.original_name),
        "file_size": File.file_size,
    }

    query = select(File).where(*filters)

    if sort_by == "stock_quantity":
        if sort_order == "asc":
            query = query.order_by(
                case((File.stock_quantity.is_(None), 1), else_=0).asc(),
                File.stock_quantity.asc(),
                File.id.desc(),
            )
        else:
            query = query.order_by(
                case((File.stock_quantity.is_(None), 1), else_=0).desc(),
                File.stock_quantity.desc(),
                File.id.desc(),
            )
    else:
        sort_column = sort_columns.get(sort_by, File.created_at)
        if sort_order == "asc":
            query = query.order_by(sort_column.asc(), File.id.asc())
        else:
            query = query.order_by(sort_column.desc(), File.id.desc())

    result = await db.execute(
        query.offset((page - 1) * page_size).limit(page_size)
    )

    summary = {
        "total_files": int(summary_row[0] or 0),
        "uploaded_file_count": int(summary_row[1] or 0),
        "text_entry_count": int(summary_row[2] or 0),
        "total_bytes": int(summary_row[3] or 0),
        "unlimited_stock_count": int(summary_row[4] or 0),
        "out_of_stock_count": int(summary_row[5] or 0),
    }

    return list(result.scalars().all()), int(total), summary


async def get_file_by_id(
    db: AsyncSession,
    file_id: int,
    project_id: Optional[int] = None,
    owner_id: Optional[int] = None,
) -> Optional[File]:
    """Get a file by ID. project_id・owner_id を渡すと、その配信者のライブラリの物だけ。"""
    query = select(File).where(File.id == file_id)

    if project_id:
        query = query.where(in_library_of(project_id))
    if owner_id:
        query = query.where(File.owner_id == owner_id)

    result = await db.execute(query)
    return result.scalar_one_or_none()


async def unlink_if_unshared(db: AsyncSession, path: str, exclude_ids: set) -> None:
    """同じ実体（file_path）を指す File が他に無いときだけ消す。ガチャを別イベントへコピーすると実体を共有する。"""
    if not path:
        return
    others = await db.scalar(select(func.count(File.id)).where(File.file_path == path, File.id.notin_(exclude_ids or {0})))
    if others:
        return
    try:
        Path(path).unlink(missing_ok=True)
    except Exception:
        pass  # Ignore file system errors


async def delete_file(
    db: AsyncSession,
    file_id: int,
    project_id: Optional[int],
    owner_id: Optional[int] = None,
) -> bool:
    """
    Delete a file from a project.

    Returns True if deleted, False if not found.
    """
    file = await get_file_by_id(db, file_id, project_id, owner_id)

    if not file:
        return False

    # Delete physical file（別イベントへのコピーで同じ実体を使っていれば残す）
    await unlink_if_unshared(db, file.file_path, exclude_ids={file.id})

    # このファイルを共通ファイルとして参照するターゲットから外す。
    # 参照を残すと common_files 内のIDが孤児になり、DLページの共通ファイル欄から
    # 静かに欠落し続ける（get_target_dl_page_data は存在するFileのみ返すため）
    from app.models.target import Target
    targets_result = await db.execute(
        select(Target).where(Target.common_files.isnot(None))
    )
    for target in targets_result.scalars().all():
        if target.common_files and file_id in target.common_files:
            target.common_files = [fid for fid in target.common_files if fid != file_id]

    # メンバーごとのファイル（#383）で使っていた分は外し、その人は景品のファイルに戻る（景品のファイルを消した時と同じく断らない）
    from sqlalchemy import delete as _delete
    from app.models.gacha import PrizeFileOverride
    await db.execute(_delete(PrizeFileOverride).where(PrizeFileOverride.file_id == file_id))

    # 配信者欄のアイコンに使っていれば外す（PostgreSQL は外部キーでも外れる。試験の SQLite は外れない）
    from app.models.user import User
    await db.execute(update(User).where(User.profile_icon_file_id == file_id).values(profile_icon_file_id=None))

    # Delete database record
    await db.delete(file)
    await db.commit()

    return True


async def get_files_by_ids(
    db: AsyncSession,
    file_ids: List[int],
    project_id: Optional[int] = None
) -> List[File]:
    """Get multiple files by their IDs."""
    if not file_ids:
        return []

    query = select(File).where(File.id.in_(file_ids))

    if project_id:
        query = query.where(in_library_of(project_id))

    result = await db.execute(query)
    return list(result.scalars().all())


async def update_file_stock(
    db: AsyncSession,
    file_id: int,
    project_id: Optional[int],
    stock_quantity: Optional[int],
    owner_id: Optional[int] = None,
) -> Optional[File]:
    """Update stock for a file. NULL means unlimited."""
    file = await get_file_by_id(db, file_id, project_id, owner_id)

    if not file:
        return None

    file.stock_quantity = stock_quantity
    await db.commit()
    await db.refresh(file)

    return file


async def update_file_kind(
    db: AsyncSession,
    file_id: int,
    project_id: Optional[int],
    item_kind: Optional[str],
    owner_id: Optional[int] = None,
) -> Optional[File]:
    """景品の種類を変える。NULL で未設定。"""
    file = await get_file_by_id(db, file_id, project_id, owner_id)
    if not file:
        return None
    file.item_kind = item_kind
    await db.commit()
    await db.refresh(file)
    return file


async def update_file_cost(
    db: AsyncSession,
    file_id: int,
    project_id: Optional[int],
    cost_yen: Optional[int],
    owner_id: Optional[int] = None,
) -> Optional[File]:
    """1 個あたりの発注原価を変える。NULL で入れていない状態。"""
    file = await get_file_by_id(db, file_id, project_id, owner_id)
    if not file:
        return None
    file.cost_yen = cost_yen
    await db.commit()
    await db.refresh(file)
    return file


def display_name_with_extension(file: File, new_name: str) -> str:
    """表示名の拡張子を保存済み実ファイルの拡張子で守る。

    保存名（filename=UUID+拡張子）から拡張子を取り、new_name の拡張子（あれば
    何であっても）をそれと置き換える。拡張子が無ければ付ける。
    text 景品と、保存名に拡張子が無いファイルは new_name をそのまま返す。
    """
    if file.file_type == "text":
        return new_name
    ext = Path(file.filename).suffix
    if not ext:
        return new_name
    return f"{Path(new_name).stem}{ext}"


async def rename_file(
    db: AsyncSession,
    file_id: int,
    project_id: Optional[int],
    original_name: str,
    user: Optional[User] = None,
    owner_id: Optional[int] = None,
) -> Optional[File]:
    """Update only the display name of a project file or text entry."""
    file = await get_file_by_id(db, file_id, project_id, owner_id)

    if not file:
        return None

    # 元の拡張子を保つ（別の拡張子は置き換え、無ければ付ける）
    new_name = display_name_with_extension(file, original_name)
    if len(new_name) > 255:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="拡張子を含めて255文字以内の名前にしてください"
        )

    old_name = file.original_name
    file.original_name = new_name
    try:
        await db.commit()
        await db.refresh(file)
    except SQLAlchemyError:
        # 更新対象が変更中に削除された場合は404扱いにする（500にしない）
        await db.rollback()
        if await get_file_by_id(db, file_id, project_id, owner_id) is None:
            return None
        raise

    logger.info(
        "file renamed: project_id=%s file_id=%d old_name=%r new_name=%r user_id=%s user_email=%s",
        project_id,
        file_id,
        old_name,
        new_name,
        getattr(user, "id", None),
        getattr(user, "email", None),
    )

    return file
