"""
File router for file upload and management.
"""
from typing import Literal
from fastapi import APIRouter, Depends, HTTPException, Request, status, UploadFile, File as FastAPIFile, Form, Query
from sqlalchemy.ext.asyncio import AsyncSession
from app.database import get_db
from app.models.user import User
from app.routers.auth import get_current_user
from app.schemas.file import (
    FileResponse, FileListResponse, FileListSummary, TextEntryCreate, FileStockUpdate, FileRename, FileKindUpdate, FileCostUpdate,
    FileTranscriptUpdate, UploadEndpointResponse, ChunkedUploadCreate, ChunkedUploadSessionResponse,
)
from app.services.file_upload import (
    upload_file,
    create_text_entry,
    get_project_files,
    delete_file,
    update_file_stock,
    update_file_kind,
    update_file_cost,
    update_file_transcript,
    upload_file_caption,
    delete_file_caption,
    rename_file,
    get_file_by_id,
)
from app.services.chunked_upload import (
    cleanup_expired_sessions,
    complete_upload,
    create_upload_session,
    discard_session,
    get_upload_session,
    list_received_chunks,
    write_chunk,
)
from app.services.project import is_project_owner
from app.config import settings
from app.utils.security import create_access_token


router = APIRouter()


@router.post("/projects/{project_id}/files/upload", response_model=FileResponse, status_code=status.HTTP_201_CREATED)
async def upload_project_file(
    project_id: int,
    file: UploadFile = FastAPIFile(...),
    stock_quantity: int | None = Form(None),
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db)
):
    """
    Upload a file to a project (Project Admin only).
    """
    if not await is_project_owner(db, current_user.id, project_id):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="この操作にはイベント管理者権限が必要です"
        )

    file_record = await upload_file(
        db=db,
        project_id=project_id,
        file=file,
        user_id=current_user.id,
        stock_quantity=stock_quantity,
    )

    return FileResponse.model_validate(file_record)

@router.get("/uploads/endpoint", response_model=UploadEndpointResponse)
async def get_upload_endpoint(
    current_user: User = Depends(get_current_user)
):
    """
    Issue the upload target for direct file uploads (URL発行).

    When a direct upload host is configured (UPLOAD_BASE_URL), returns its
    base URL and a short-lived bearer token; clients upload to
    ``{base_url}/api/projects/{id}/files/upload`` with
    ``Authorization: Bearer {token}``. With no direct host configured,
    base_url is null and clients upload same-origin with cookies as before.
    """
    if not settings.UPLOAD_BASE_URL:
        return UploadEndpointResponse(base_url=None, token=None)
    token = create_access_token(data={"sub": current_user.id})
    return UploadEndpointResponse(
        base_url=settings.UPLOAD_BASE_URL.rstrip("/"),
        token=token,
        expires_in=settings.ACCESS_TOKEN_EXPIRE_MINUTES * 60,
    )


@router.post(
    "/projects/{project_id}/files/uploads",
    response_model=ChunkedUploadSessionResponse,
    status_code=status.HTTP_201_CREATED,
)
async def create_chunked_upload(
    project_id: int,
    data: ChunkedUploadCreate,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db)
):
    """
    チャンク分割アップロードのセッションを作成する（Project Admin only）。
    Cloudflare の 100MB ボディ制限を回避するため、ファイルを
    chunk_size ずつに分けて PUT /api/uploads/{upload_id}/chunks/{index} で送る。
    """
    if not await is_project_owner(db, current_user.id, project_id):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="この操作にはイベント管理者権限が必要です"
        )

    # 作成時に TTL を過ぎたセッションを掃除する（失敗しても作成は妨げない）
    cleanup_expired_sessions()

    session = await create_upload_session(
        db=db,
        project_id=project_id,
        user_id=current_user.id,
        filename=data.filename,
        size=data.size,
        content_type=data.content_type,
        stock_quantity=data.stock_quantity,
        item_kind=data.item_kind,
    )
    return ChunkedUploadSessionResponse(**session)


@router.put(
    "/uploads/{upload_id}/chunks/{index}",
    status_code=status.HTTP_204_NO_CONTENT,
)
async def upload_chunk(
    upload_id: str,
    index: int,
    request: Request,
    current_user: User = Depends(get_current_user)
):
    """
    チャンク（生バイト列）を送る。同じ index の再送は上書きで成功する（冪等）。
    長さは最後以外 chunk_size、最後は size - chunk_size*(total_chunks-1)。
    """
    meta = await get_upload_session(upload_id, current_user.id)
    content_length = request.headers.get("content-length")
    if content_length is not None and not content_length.isdigit():
        content_length = None
    await write_chunk(
        meta,
        index,
        request.stream(),
        content_length=int(content_length) if content_length is not None else None,
    )


@router.get(
    "/uploads/{upload_id}",
    response_model=ChunkedUploadSessionResponse,
)
async def get_chunked_upload_status(
    upload_id: str,
    current_user: User = Depends(get_current_user)
):
    """チャンクアップロードの受信済み状態を返す（再開用）。"""
    meta = await get_upload_session(upload_id, current_user.id)
    return ChunkedUploadSessionResponse(
        upload_id=meta["upload_id"],
        chunk_size=meta["chunk_size"],
        total_chunks=meta["total_chunks"],
        received=list_received_chunks(meta),
    )


@router.post(
    "/uploads/{upload_id}/complete",
    response_model=FileResponse,
    status_code=status.HTTP_201_CREATED,
)
async def complete_chunked_upload(
    upload_id: str,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db)
):
    """受信済みチャンクを 1 つのファイルに確定し、File レコードを作る。"""
    meta = await get_upload_session(upload_id, current_user.id)
    file_record = await complete_upload(db, meta)
    return FileResponse.model_validate(file_record)


@router.delete(
    "/uploads/{upload_id}",
    status_code=status.HTTP_204_NO_CONTENT,
)
async def abort_chunked_upload(
    upload_id: str,
    current_user: User = Depends(get_current_user)
):
    """チャンクアップロードのセッションを中止して消す。"""
    meta = await get_upload_session(upload_id, current_user.id)
    discard_session(meta["upload_id"])


@router.get("/projects/{project_id}/files", response_model=FileListResponse)
async def list_project_files(
    project_id: int,
    search: str | None = Query(None),
    file_type: Literal["file", "text"] | None = Query(None),
    media: Literal["image", "video", "audio", "other"] | None = Query(None),
    stock_status: Literal["all", "unlimited", "finite", "out_of_stock"] = Query("all"),
    sort_by: Literal["created_at", "original_name", "file_size", "stock_quantity"] = Query("created_at"),
    sort_order: Literal["asc", "desc"] = Query("desc"),
    page: int = Query(1, ge=1),
    page_size: int = Query(50, ge=1, le=200),
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db)
):
    """
    List all files in a project (Project Admin only).
    """
    if not await is_project_owner(db, current_user.id, project_id):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="この操作にはイベント管理者権限が必要です"
        )

    files, total, summary = await get_project_files(
        db,
        project_id,
        search=search,
        file_type=file_type,
        media=media,
        stock_status=stock_status,
        sort_by=sort_by,
        sort_order=sort_order,
        page=page,
        page_size=page_size,
    )

    return FileListResponse(
        items=[FileResponse.model_validate(f) for f in files],
        total=total,
        page=page,
        page_size=page_size,
        pages=(total + page_size - 1) // page_size if total > 0 else 0,
        summary=FileListSummary.model_validate(summary),
    )


@router.post("/projects/{project_id}/files/text", response_model=FileResponse, status_code=status.HTTP_201_CREATED)
async def create_text_entry_file(
    project_id: int,
    data: TextEntryCreate,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db)
):
    """
    Create a text entry (external DL link etc.) as a prize. No storage quota consumed.
    """
    if not await is_project_owner(db, current_user.id, project_id):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="この操作にはイベント管理者権限が必要です"
        )

    file_record = await create_text_entry(
        db=db,
        project_id=project_id,
        label=data.label,
        content=data.content,
        user_id=current_user.id,
        stock_quantity=data.stock_quantity,
    )

    return FileResponse.model_validate(file_record)


@router.patch("/projects/{project_id}/files/{file_id}", response_model=FileResponse)
async def rename_project_file(
    project_id: int,
    file_id: int,
    data: FileRename,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db)
):
    """Rename a project file or text entry (Project Admin only)."""
    if not await is_project_owner(db, current_user.id, project_id):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="この操作にはイベント管理者権限が必要です"
        )

    file_record = await rename_file(
        db=db,
        file_id=file_id,
        project_id=project_id,
        original_name=data.original_name,
        user=current_user,
    )

    if not file_record:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="ファイルが見つかりません"
        )

    return FileResponse.model_validate(file_record)


@router.patch("/projects/{project_id}/files/{file_id}/stock", response_model=FileResponse)
async def update_project_file_stock(
    project_id: int,
    file_id: int,
    data: FileStockUpdate,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db)
):
    """
    Update stock for a project file (Project Admin only).
    """
    if not await is_project_owner(db, current_user.id, project_id):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="この操作にはイベント管理者権限が必要です"
        )

    file_record = await update_file_stock(
        db=db,
        file_id=file_id,
        project_id=project_id,
        stock_quantity=data.stock_quantity,
    )

    if not file_record:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="ファイルが見つかりません"
        )

    return FileResponse.model_validate(file_record)


@router.patch("/projects/{project_id}/files/{file_id}/kind", response_model=FileResponse)
async def update_project_file_kind(
    project_id: int,
    file_id: int,
    data: FileKindUpdate,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db)
):
    """景品の種類を変える（Project Admin only）。"""
    if not await is_project_owner(db, current_user.id, project_id):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="この操作にはイベント管理者権限が必要です"
        )
    file_record = await update_file_kind(db=db, file_id=file_id, project_id=project_id, item_kind=data.item_kind)
    if not file_record:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="ファイルが見つかりません")
    return FileResponse.model_validate(file_record)


@router.patch("/projects/{project_id}/files/{file_id}/cost", response_model=FileResponse)
async def update_project_file_cost(
    project_id: int,
    file_id: int,
    data: FileCostUpdate,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db)
):
    """1 個あたりの発注原価を変える（Project Admin only）。"""
    if not await is_project_owner(db, current_user.id, project_id):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="この操作にはイベント管理者権限が必要です"
        )
    file_record = await update_file_cost(db=db, file_id=file_id, project_id=project_id, cost_yen=data.cost_yen)
    if not file_record:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="ファイルが見つかりません")
    return FileResponse.model_validate(file_record)


@router.patch("/projects/{project_id}/files/{file_id}/transcript", response_model=FileResponse)
async def update_project_file_transcript(
    project_id: int,
    file_id: int,
    data: FileTranscriptUpdate,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db)
):
    """音声・動画ファイルの文字起こしを更新する（Project Admin only）。"""
    if not await is_project_owner(db, current_user.id, project_id):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="この操作にはイベント管理者権限が必要です"
        )
    file_record = await update_file_transcript(db=db, file_id=file_id, project_id=project_id, transcript=data.transcript)
    if not file_record:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="ファイルが見つかりません")
    return FileResponse.model_validate(file_record)


@router.put("/projects/{project_id}/files/{file_id}/caption", response_model=FileResponse)
async def upload_project_file_caption(
    project_id: int,
    file_id: int,
    file: UploadFile = FastAPIFile(...),
    caption_lang: str | None = Form(None),
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db)
):
    """動画ファイルに WebVTT 字幕をアップロードする（Project Admin only）。"""
    if not await is_project_owner(db, current_user.id, project_id):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="この操作にはイベント管理者権限が必要です"
        )
    file_record = await upload_file_caption(
        db=db, file_id=file_id, project_id=project_id, upload=file, caption_lang=caption_lang,
    )
    if not file_record:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="ファイルが見つかりません")
    return FileResponse.model_validate(file_record)


@router.delete("/projects/{project_id}/files/{file_id}/caption", response_model=FileResponse)
async def delete_project_file_caption(
    project_id: int,
    file_id: int,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db)
):
    """動画ファイルの WebVTT 字幕を削除する（Project Admin only）。"""
    if not await is_project_owner(db, current_user.id, project_id):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="この操作にはイベント管理者権限が必要です"
        )
    file_record = await delete_file_caption(db=db, file_id=file_id, project_id=project_id)
    if not file_record:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="ファイルが見つかりません")
    return FileResponse.model_validate(file_record)


@router.delete("/projects/{project_id}/files/{file_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_project_file(
    project_id: int,
    file_id: int,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db)
):
    """
    Delete a file from a project (Project Admin only).
    """
    if not await is_project_owner(db, current_user.id, project_id):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="この操作にはイベント管理者権限が必要です"
        )

    deleted = await delete_file(db, file_id, project_id)

    if not deleted:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="ファイルが見つかりません"
        )




# ---- 景品ライブラリ（配信者の全部の景品ファイル、イベントを選ばない口、2026-11-22）
# どのイベントのガチャからでも同じファイルを使う。上の /projects/{id}/files も同じライブラリを見る。

@router.get("/files", response_model=FileListResponse)
async def list_library_files(
    search: str | None = Query(None),
    file_type: Literal["file", "text"] | None = Query(None),
    media: Literal["image", "video", "audio", "other"] | None = Query(None),
    stock_status: Literal["all", "unlimited", "finite", "out_of_stock"] = Query("all"),
    sort_by: Literal["created_at", "original_name", "file_size", "stock_quantity"] = Query("created_at"),
    sort_order: Literal["asc", "desc"] = Query("desc"),
    page: int = Query(1, ge=1),
    page_size: int = Query(50, ge=1, le=200),
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db)
):
    files, total, summary = await get_project_files(
        db, None, search=search, file_type=file_type, media=media, stock_status=stock_status,
        sort_by=sort_by, sort_order=sort_order, page=page, page_size=page_size, owner_id=current_user.id,
    )
    return FileListResponse(
        items=[FileResponse.model_validate(f) for f in files],
        total=total, page=page, page_size=page_size,
        pages=(total + page_size - 1) // page_size if total > 0 else 0,
        summary=FileListSummary.model_validate(summary),
    )


@router.post("/files/uploads", response_model=ChunkedUploadSessionResponse, status_code=status.HTTP_201_CREATED)
async def create_library_chunked_upload(
    data: ChunkedUploadCreate,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db)
):
    cleanup_expired_sessions()
    session = await create_upload_session(
        db=db, project_id=None, user_id=current_user.id, filename=data.filename,
        size=data.size, content_type=data.content_type, stock_quantity=data.stock_quantity,
        item_kind=data.item_kind,
    )
    return ChunkedUploadSessionResponse(**session)


@router.post("/files/text", response_model=FileResponse, status_code=status.HTTP_201_CREATED)
async def create_library_text_entry(
    data: TextEntryCreate,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db)
):
    file_record = await create_text_entry(
        db=db, project_id=None, label=data.label, content=data.content,
        user_id=current_user.id, stock_quantity=data.stock_quantity, owner_id=current_user.id,
    )
    return FileResponse.model_validate(file_record)


@router.patch("/files/{file_id}", response_model=FileResponse)
async def rename_library_file(
    file_id: int,
    data: FileRename,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db)
):
    file_record = await rename_file(db=db, file_id=file_id, project_id=None, original_name=data.original_name,
                                    user=current_user, owner_id=current_user.id)
    if not file_record:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="ファイルが見つかりません")
    return FileResponse.model_validate(file_record)


@router.patch("/files/{file_id}/stock", response_model=FileResponse)
async def update_library_file_stock(
    file_id: int,
    data: FileStockUpdate,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db)
):
    file_record = await update_file_stock(db=db, file_id=file_id, project_id=None,
                                          stock_quantity=data.stock_quantity, owner_id=current_user.id)
    if not file_record:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="ファイルが見つかりません")
    return FileResponse.model_validate(file_record)


@router.patch("/files/{file_id}/kind", response_model=FileResponse)
async def update_library_file_kind(
    file_id: int,
    data: FileKindUpdate,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db)
):
    file_record = await update_file_kind(db=db, file_id=file_id, project_id=None,
                                         item_kind=data.item_kind, owner_id=current_user.id)
    if not file_record:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="ファイルが見つかりません")
    return FileResponse.model_validate(file_record)


@router.delete("/files/{file_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_library_file(
    file_id: int,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db)
):
    if not await delete_file(db, file_id, None, owner_id=current_user.id):
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="ファイルが見つかりません")


@router.get("/files/{file_id}/content")
async def read_library_file(
    file_id: int,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db)
):
    """自分のライブラリのファイルの中身（お品書きの画像をブラウザで作るため。サーバーは画像を作らない）。"""
    import os
    from fastapi.responses import FileResponse as RawFile
    f = await get_file_by_id(db, file_id, owner_id=current_user.id)
    if not f or f.file_type != "file" or not f.file_path or not os.path.exists(f.file_path):
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="ファイルが見つかりません")
    return RawFile(path=f.file_path, media_type=f.mime_type or "application/octet-stream")


@router.patch("/files/{file_id}/cost", response_model=FileResponse)
async def update_library_file_cost(
    file_id: int,
    data: FileCostUpdate,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db)
):
    file_record = await update_file_cost(db=db, file_id=file_id, project_id=None,
                                         cost_yen=data.cost_yen, owner_id=current_user.id)
    if not file_record:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="ファイルが見つかりません")
    return FileResponse.model_validate(file_record)


@router.patch("/files/{file_id}/transcript", response_model=FileResponse)
async def update_library_file_transcript(
    file_id: int,
    data: FileTranscriptUpdate,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db)
):
    file_record = await update_file_transcript(
        db=db, file_id=file_id, project_id=None, transcript=data.transcript, owner_id=current_user.id,
    )
    if not file_record:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="ファイルが見つかりません")
    return FileResponse.model_validate(file_record)


@router.put("/files/{file_id}/caption", response_model=FileResponse)
async def upload_library_file_caption(
    file_id: int,
    file: UploadFile = FastAPIFile(...),
    caption_lang: str | None = Form(None),
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db)
):
    file_record = await upload_file_caption(
        db=db, file_id=file_id, project_id=None, upload=file, caption_lang=caption_lang, owner_id=current_user.id,
    )
    if not file_record:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="ファイルが見つかりません")
    return FileResponse.model_validate(file_record)


@router.delete("/files/{file_id}/caption", response_model=FileResponse)
async def delete_library_file_caption(
    file_id: int,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db)
):
    file_record = await delete_file_caption(db=db, file_id=file_id, project_id=None, owner_id=current_user.id)
    if not file_record:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="ファイルが見つかりません")
    return FileResponse.model_validate(file_record)
