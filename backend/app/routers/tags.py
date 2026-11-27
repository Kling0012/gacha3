"""
Prize tag router for managing prize tags.
"""
from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from typing import List, Optional
from pydantic import BaseModel, Field
from datetime import datetime

from app.database import get_db
from app.models.user import User
from app.routers.auth import get_current_user
from app.services.prize_tag import (
    get_project_tags,
    create_tag,
    update_tag,
    delete_tag,
    ensure_default_tags,
)
from app.services.project import is_project_owner

router = APIRouter()


# ============== Schemas ==============

class PrizeTagCreate(BaseModel):
    name: str = Field(..., min_length=1, max_length=100)
    gacha_set_id: Optional[int] = Field(None, description="このガチャのレアリティとして作る（2026-11-27 からはガチャごと）")
    color: Optional[str] = Field(None, max_length=7)
    probability: Optional[float] = Field(None, ge=0, le=100, description="タグ確率（％） - 固定確率モード用")
    sort_order: int = Field(default=0)


class PrizeTagUpdate(BaseModel):
    name: Optional[str] = Field(None, min_length=1, max_length=100)
    color: Optional[str] = Field(None, max_length=7)
    probability: Optional[float] = Field(None, ge=0, le=100, description="タグ確率（％）")
    sort_order: Optional[int] = None


class PrizeTagResponse(BaseModel):
    id: int
    project_id: int
    gacha_set_id: Optional[int] = None
    name: str
    color: Optional[str] = None
    probability: Optional[float] = None
    sort_order: int
    created_at: datetime

    class Config:
        from_attributes = True


class PrizeTagListResponse(BaseModel):
    items: List[PrizeTagResponse]
    total: int


# ============== Endpoints ==============

@router.get("/projects/{project_id}/tags", response_model=PrizeTagListResponse)
async def list_tags(
    project_id: int,
    gacha_set_id: Optional[int] = Query(None, description="このガチャのレアリティだけ"),
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db)
):
    """List all prize tags for a project."""
    if not await is_project_owner(db, current_user.id, project_id):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="この操作にはプロジェクトオーナー権限が必要です"
        )

    tags = await get_project_tags(db, project_id, gacha_set_id)
    items = [
        PrizeTagResponse(
            id=t.id,
            project_id=t.project_id,
            gacha_set_id=t.gacha_set_id,
            name=t.name,
            color=t.color,
            probability=float(t.probability) if t.probability is not None else None,
            sort_order=t.sort_order,
            created_at=t.created_at,
        )
        for t in tags
    ]
    return PrizeTagListResponse(items=items, total=len(items))


@router.post("/projects/{project_id}/tags", response_model=PrizeTagResponse, status_code=status.HTTP_201_CREATED)
async def create_new_tag(
    project_id: int,
    tag_data: PrizeTagCreate,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db)
):
    """Create a new prize tag."""
    if not await is_project_owner(db, current_user.id, project_id):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="この操作にはプロジェクトオーナー権限が必要です"
        )

    if tag_data.gacha_set_id is not None:
        from app.models.gacha import GachaSet
        owner = await db.scalar(select(GachaSet.project_id).where(GachaSet.id == tag_data.gacha_set_id))
        if owner != project_id:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="ガチャが見つかりません")

    tag = await create_tag(
        db=db,
        project_id=project_id,
        gacha_set_id=tag_data.gacha_set_id,
        name=tag_data.name,
        color=tag_data.color,
        probability=tag_data.probability,
        sort_order=tag_data.sort_order
    )
    return PrizeTagResponse(
        id=tag.id,
        project_id=tag.project_id,
        gacha_set_id=tag.gacha_set_id,
        name=tag.name,
        color=tag.color,
        probability=float(tag.probability) if tag.probability is not None else None,
        sort_order=tag.sort_order,
        created_at=tag.created_at,
    )


@router.patch("/projects/{project_id}/tags/{tag_id}", response_model=PrizeTagResponse)
async def update_existing_tag(
    project_id: int,
    tag_id: int,
    tag_data: PrizeTagUpdate,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db)
):
    """Update a prize tag."""
    if not await is_project_owner(db, current_user.id, project_id):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="この操作にはプロジェクトオーナー権限が必要です"
        )

    tag = await update_tag(
        db=db,
        tag_id=tag_id,
        project_id=project_id,
        name=tag_data.name,
        color=tag_data.color,
        probability=tag_data.probability,
        sort_order=tag_data.sort_order
    )
    return PrizeTagResponse(
        id=tag.id,
        project_id=tag.project_id,
        gacha_set_id=tag.gacha_set_id,
        name=tag.name,
        color=tag.color,
        probability=float(tag.probability) if tag.probability is not None else None,
        sort_order=tag.sort_order,
        created_at=tag.created_at,
    )


@router.delete("/projects/{project_id}/tags/{tag_id}", status_code=status.HTTP_204_NO_CONTENT)
async def remove_tag(
    project_id: int,
    tag_id: int,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db)
):
    """Delete a prize tag."""
    if not await is_project_owner(db, current_user.id, project_id):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="この操作にはプロジェクトオーナー権限が必要です"
        )

    await delete_tag(db, tag_id, project_id)


@router.post("/projects/{project_id}/tags/init-defaults", response_model=PrizeTagListResponse)
async def initialize_default_tags(
    project_id: int,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db)
):
    """Initialize default tags (N, R, SR, SSR, UR, LR) for a project."""
    if not await is_project_owner(db, current_user.id, project_id):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="この操作にはプロジェクトオーナー権限が必要です"
        )

    tags = await ensure_default_tags(db, project_id)
    items = [
        PrizeTagResponse(
            id=t.id,
            project_id=t.project_id,
            gacha_set_id=t.gacha_set_id,
            name=t.name,
            color=t.color,
            probability=float(t.probability) if t.probability is not None else None,
            sort_order=t.sort_order,
            created_at=t.created_at,
        )
        for t in tags
    ]
    return PrizeTagListResponse(items=items, total=len(items))
