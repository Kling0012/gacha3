"""
File router for file upload and management.
"""
from typing import Literal
from fastapi import APIRouter, Depends, HTTPException, status, UploadFile, File as FastAPIFile, Form, Query
from sqlalchemy.ext.asyncio import AsyncSession
from app.database import get_db
from app.models.user import User
from app.routers.auth import get_current_user
from app.schemas.file import FileResponse, FileListResponse, FileListSummary, TextEntryCreate, FileStockUpdate, UploadEndpointResponse
from app.services.file_upload import (
    upload_file,
    create_text_entry,
    get_project_files,
    delete_file,
    update_file_stock,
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
            detail="この操作にはプロジェクト管理者権限が必要です"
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


@router.get("/projects/{project_id}/files", response_model=FileListResponse)
async def list_project_files(
    project_id: int,
    search: str | None = Query(None),
    file_type: Literal["file", "text"] | None = Query(None),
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
            detail="この操作にはプロジェクト管理者権限が必要です"
        )

    files, total, summary = await get_project_files(
        db,
        project_id,
        search=search,
        file_type=file_type,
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
            detail="この操作にはプロジェクト管理者権限が必要です"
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
            detail="この操作にはプロジェクト管理者権限が必要です"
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
            detail="この操作にはプロジェクト管理者権限が必要です"
        )

    deleted = await delete_file(db, file_id, project_id)

    if not deleted:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="ファイルが見つかりません"
        )
