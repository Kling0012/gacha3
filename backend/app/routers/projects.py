"""
Project router for project management.
Simplified: Owner-based access control.
"""
from fastapi import APIRouter, Depends, HTTPException, status, Query
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, and_
from sqlalchemy.orm import selectinload
from typing import Optional, List
import math

from app.database import get_db
from app.models.user import User
from app.models.project import Project
from app.models.gacha import GachaSet, GachaRoll
from app.models.gacha import GachaListener, GachaPrize
from app.models.prize_tag import PrizeTag
from app.models.target import Target
from app.routers.auth import get_current_user
from app.schemas.project import (
    ProjectCreate,
    ProjectResponse,
    ProjectListResponse,
    ProjectUpdate,
    LocalGachaImportPayload,
)
from app.services.project import (
    create_project,
    get_project_by_id,
    get_project_with_counts,
    list_public_projects,
    get_user_projects,
    is_project_owner,
    update_project,
    archive_project,
    delete_project,
)


router = APIRouter()


@router.post("/import-local", status_code=status.HTTP_201_CREATED)
async def import_local_gacha(
    payload: LocalGachaImportPayload,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """Import a local gacha configuration as a new draft project."""
    tag_ids = {tag.local_id for tag in payload.tags}
    prize_ids = {
        prize.local_id
        for imported_set in payload.gacha_sets
        for prize in imported_set.prizes
    }
    for imported_set in payload.gacha_sets:
        for prize in imported_set.prizes:
            if prize.tag_local_id is not None and prize.tag_local_id not in tag_ids:
                raise HTTPException(
                    status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                    detail=f"未知のタグ参照です: {prize.tag_local_id}",
                )
        for listener in imported_set.listeners:
            if listener.prize_local_id not in prize_ids:
                raise HTTPException(
                    status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                    detail=f"未知の景品参照です: {listener.prize_local_id}",
                )

    project = Project(
        name=payload.project.name,
        description=payload.project.description,
        is_public=payload.project.is_public,
        allow_search=payload.project.allow_search,
        created_by=current_user.id,
    )
    db.add(project)
    await db.flush()

    tag_id_map: dict[str, int] = {}
    prize_id_map: dict[str, int] = {}
    listener_id_map: dict[str, int] = {}
    set_id_map: dict[str, int] = {}
    listener_responses: list[dict] = []
    set_responses: list[dict] = []

    for tag_data in payload.tags:
        tag = PrizeTag(
            project_id=project.id,
            name=tag_data.name,
            color=tag_data.color,
            probability=tag_data.probability,
            sort_order=tag_data.sort_order,
        )
        db.add(tag)
        await db.flush()
        tag_id_map[tag_data.local_id] = tag.id

    for set_data in payload.gacha_sets:
        pity = set_data.pity or {}
        gacha_set = GachaSet(
            project_id=project.id,
            name=set_data.name,
            description=set_data.description,
            draw_mode=set_data.draw_mode,
            probability_mode=set_data.probability_mode,
            pity_enabled=bool(pity.get("enabled", False)),
            pity_count=pity.get("count"),
            point_settings=set_data.point_settings,
        )
        db.add(gacha_set)
        await db.flush()
        set_id_map[set_data.local_id] = gacha_set.id

        for prize_data in set_data.prizes:
            prize = GachaPrize(
                gacha_set_id=gacha_set.id,
                tag_id=(
                    tag_id_map[prize_data.tag_local_id]
                    if prize_data.tag_local_id is not None
                    else None
                ),
                name=prize_data.name,
                description=prize_data.description,
                weight=prize_data.weight,
                is_lose=prize_data.is_lose,
                lose_message=prize_data.lose_message,
            )
            db.add(prize)
            await db.flush()
            prize_id_map[prize_data.local_id] = prize.id

        for listener_data in set_data.listeners:
            listener = GachaListener(
                gacha_set_id=gacha_set.id,
                prize_id=prize_id_map[listener_data.prize_local_id],
                event=listener_data.event,
                action=listener_data.action,
            )
            db.add(listener)
            await db.flush()
            listener_id_map[listener_data.local_id] = listener.id
            listener_responses.append(
                {
                    "id": listener.id,
                    "event": listener.event,
                    "prize_id": listener.prize_id,
                    "action": listener.action,
                }
            )

        set_responses.append(
            {
                "id": gacha_set.id,
                "project_id": gacha_set.project_id,
                "name": gacha_set.name,
                "description": gacha_set.description,
                "draw_mode": gacha_set.draw_mode,
                "probability_mode": gacha_set.probability_mode,
                "status": gacha_set.status,
                "pity_enabled": gacha_set.pity_enabled,
                "pity_count": gacha_set.pity_count,
                "point_settings": gacha_set.point_settings,
            }
        )

    await db.commit()
    return {
        "project_id": project.id,
        "gacha_sets": set_responses,
        "gacha_set_id_map": set_id_map,
        "tag_id_map": tag_id_map,
        "prize_id_map": prize_id_map,
        "listeners": listener_responses,
        "listener_id_map": listener_id_map,
    }


# ============== Project CRUD ==============

@router.post("", response_model=ProjectResponse, status_code=status.HTTP_201_CREATED)
async def create_new_project(
    project_data: ProjectCreate,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db)
):
    """
    Create a new project (any authenticated user).
    """
    project = await create_project(
        db=db,
        name=project_data.name,
        owner_user_id=current_user.id,
        description=project_data.description,
        is_public=project_data.is_public,
        password=project_data.password,
        allow_search=project_data.allow_search
    )

    return ProjectResponse(
        id=project.id,
        name=project.name,
        description=project.description,
        is_public=project.is_public,
        has_password=project.password is not None,
        allow_search=project.allow_search,
        created_by=project.created_by,
        status=project.status,
        created_at=project.created_at,
        target_count=0,
        gacha_set_count=0,
        is_owner=True
    )


# ============== Public Endpoints ==============

@router.get("", response_model=ProjectListResponse)
async def list_projects(
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
    search: Optional[str] = Query(None),
    db: AsyncSession = Depends(get_db)
):
    """
    List public projects with optional search.
    """
    projects, total = await list_public_projects(
        db=db,
        page=page,
        page_size=page_size,
        search=search
    )

    # Get counts for each project
    items = []
    for project in projects:
        counts = await get_project_with_counts(db, project.id)
        items.append(ProjectResponse(
            id=project.id,
            name=project.name,
            description=project.description,
            is_public=project.is_public,
            has_password=project.password is not None,
            allow_search=project.allow_search,
            created_by=project.created_by,
            status=project.status,
            created_at=project.created_at,
            target_count=counts["target_count"] if counts else 0,
            gacha_set_count=counts["gacha_set_count"] if counts else 0,
            is_owner=False
        ))

    return ProjectListResponse(
        items=items,
        total=total,
        page=page,
        page_size=page_size,
        pages=math.ceil(total / page_size) if total > 0 else 0
    )


# ============== User Endpoints ==============

@router.get("/user/my-projects", response_model=dict)
async def get_my_projects(
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db)
):
    """
    Get all projects owned by the current user.
    """
    projects = await get_user_projects(db, current_user.id)

    result = []
    for project in projects:
        counts = await get_project_with_counts(db, project.id)
        result.append({
            "id": project.id,
            "name": project.name,
            "description": project.description,
            "status": project.status,
            "is_public": project.is_public,
            "created_at": project.created_at.isoformat(),
            "target_count": counts["target_count"] if counts else 0,
            "file_count": counts["file_count"] if counts else 0,
            "gacha_set_count": counts["gacha_set_count"] if counts else 0,
        })

    return {"projects": result}


@router.get("/{project_id}", response_model=ProjectResponse)
async def get_project(
    project_id: int,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db)
):
    """
    Get a project by ID.
    SECURITY FIX (AUTHZ-VULN-01): Only project owner can access project details.
    """
    counts = await get_project_with_counts(db, project_id)

    if not counts:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="プロジェクトが見つかりません"
        )

    project = counts["project"]
    is_owner = await is_project_owner(db, current_user.id, project_id)

    # SECURITY FIX (AUTHZ-VULN-01): Enforce ownership check
    if not is_owner:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="このプロジェクトにアクセスする権限がありません"
        )

    return ProjectResponse(
        id=project.id,
        name=project.name,
        description=project.description,
        is_public=project.is_public,
        has_password=project.password is not None,
        allow_search=project.allow_search,
        created_by=project.created_by,
        status=project.status,
        created_at=project.created_at,
        target_count=counts["target_count"],
        gacha_set_count=counts["gacha_set_count"],
        is_owner=is_owner
    )


# ============== Project Owner Endpoints ==============


@router.patch("/{project_id}", response_model=ProjectResponse)
async def update_project_endpoint(
    project_id: int,
    project_data: ProjectUpdate,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db)
):
    """
    Update project settings (Owner only).
    """
    project = await update_project(
        db=db,
        project_id=project_id,
        user_id=current_user.id,
        name=project_data.name,
        description=project_data.description,
        is_public=project_data.is_public,
        password=project_data.password,
        allow_search=project_data.allow_search
    )

    counts = await get_project_with_counts(db, project.id)

    return ProjectResponse(
        id=project.id,
        name=project.name,
        description=project.description,
        is_public=project.is_public,
        has_password=project.password is not None,
        allow_search=project.allow_search,
        created_by=project.created_by,
        status=project.status,
        created_at=project.created_at,
        target_count=counts["target_count"] if counts else 0,
        gacha_set_count=counts["gacha_set_count"] if counts else 0,
        is_owner=True
    )


@router.post("/{project_id}/archive")
async def archive_project_endpoint(
    project_id: int,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db)
):
    """
    Archive a project (Owner only).
    """
    project = await archive_project(
        db=db,
        project_id=project_id,
        user_id=current_user.id
    )

    return {"message": "プロジェクトをアーカイブしました", "status": project.status}


@router.delete("/{project_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_project_endpoint(
    project_id: int,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db)
):
    """
    Permanently delete a project and all associated data (Owner only).
    """
    await delete_project(
        db=db,
        project_id=project_id,
        user_id=current_user.id
    )


# ============== Gacha Roll History ==============

@router.get("/{project_id}/gacha-history")
async def get_project_gacha_history(
    project_id: int,
    target_id: Optional[int] = Query(None, description="対象者IDでフィルタ"),
    gacha_set_id: Optional[int] = Query(None, description="ガチャセットIDでフィルタ"),
    target_name: Optional[str] = Query(None, description="対象者名で検索"),
    page: int = Query(1, ge=1),
    page_size: int = Query(50, ge=1, le=200),
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db)
):
    """
    Get gacha roll history for a project.
    SECURITY FIX (AUTHZ-VULN-02): Only project owner can access gacha history.
    Supports filtering by target_id, gacha_set_id, and target_name search.
    """
    # Verify project exists
    counts = await get_project_with_counts(db, project_id)
    if not counts:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="プロジェクトが見つかりません"
        )

    # SECURITY FIX (AUTHZ-VULN-02): Enforce ownership check
    if not await is_project_owner(db, current_user.id, project_id):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="このプロジェクトの履歴にアクセスする権限がありません"
        )

    # Build query for gacha rolls
    query = (
        select(GachaRoll)
        .options(
            selectinload(GachaRoll.target),
            selectinload(GachaRoll.gacha_set),
            selectinload(GachaRoll.prize)
        )
        .join(GachaSet, GachaRoll.gacha_set_id == GachaSet.id)
        .where(GachaSet.project_id == project_id)
    )

    # Apply filters
    if target_id:
        query = query.where(GachaRoll.target_id == target_id)

    if gacha_set_id:
        query = query.where(GachaRoll.gacha_set_id == gacha_set_id)

    if target_name:
        # Join with target and filter by name (case-insensitive partial match)
        query = query.join(Target, GachaRoll.target_id == Target.id)
        query = query.where(Target.name.ilike(f"%{target_name}%"))

    # Count total
    count_query = (
        select(GachaRoll.id)
        .join(GachaSet, GachaRoll.gacha_set_id == GachaSet.id)
        .where(GachaSet.project_id == project_id)
    )
    if target_id:
        count_query = count_query.where(GachaRoll.target_id == target_id)
    if gacha_set_id:
        count_query = count_query.where(GachaRoll.gacha_set_id == gacha_set_id)
    if target_name:
        count_query = count_query.join(Target, GachaRoll.target_id == Target.id)
        count_query = count_query.where(Target.name.ilike(f"%{target_name}%"))

    count_result = await db.execute(count_query)
    total = len(count_result.fetchall())

    # Apply pagination and ordering
    query = query.order_by(GachaRoll.rolled_at.desc())
    query = query.offset((page - 1) * page_size).limit(page_size)

    result = await db.execute(query)
    rolls = list(result.scalars().all())

    # Build response
    items = []
    for roll in rolls:
        items.append({
            "id": roll.id,
            "target_id": roll.target_id,
            "target_name": roll.target.name if roll.target else None,
            "gacha_set_id": roll.gacha_set_id,
            "gacha_set_name": roll.gacha_set.name if roll.gacha_set else None,
            "prize_id": roll.gacha_prize_id,
            "prize_name": roll.prize.name if roll.prize else None,
            "is_lose": roll.prize.is_lose if roll.prize else False,
            "file_id": roll.prize.file_id if roll.prize and not roll.prize.is_lose else None,
            "roll_number": roll.roll_number,
            "rolled_at": roll.rolled_at.isoformat() if roll.rolled_at else None,
        })

    return {
        "items": items,
        "total": total,
        "page": page,
        "page_size": page_size,
        "pages": math.ceil(total / page_size) if total > 0 else 0
    }


@router.get("/{project_id}/gacha-history/gacha-sets")
async def get_project_gacha_sets_for_filter(
    project_id: int,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db)
):
    """
    Get list of gacha sets for a project (for filter dropdown).
    SECURITY FIX (AUTHZ-VULN-02): Only project owner can access.
    """
    # Verify project exists
    counts = await get_project_with_counts(db, project_id)
    if not counts:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="プロジェクトが見つかりません"
        )

    # SECURITY FIX: Enforce ownership check
    if not await is_project_owner(db, current_user.id, project_id):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="このプロジェクトにアクセスする権限がありません"
        )

    # Get all gacha sets for this project
    result = await db.execute(
        select(GachaSet)
        .options(selectinload(GachaSet.rolls))
        .where(GachaSet.project_id == project_id)
        .order_by(GachaSet.created_at.desc())
    )
    gacha_sets = list(result.scalars().all())

    return {
        "items": [
            {
                "id": gs.id,
                "name": gs.name,
                "status": gs.status,
                "roll_count": len(gs.rolls) if gs.rolls else 0,
            }
            for gs in gacha_sets
        ]
    }


@router.get("/{project_id}/gacha-history/targets")
async def get_project_targets_for_filter(
    project_id: int,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db)
):
    """
    Get list of targets that have gacha rolls for filtering.
    SECURITY FIX (AUTHZ-VULN-02): Only project owner can access.
    """
    # Verify project exists
    counts = await get_project_with_counts(db, project_id)
    if not counts:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="プロジェクトが見つかりません"
        )

    # SECURITY FIX: Enforce ownership check
    if not await is_project_owner(db, current_user.id, project_id):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="このプロジェクトにアクセスする権限がありません"
        )

    # Get targets that have rolls in this project
    result = await db.execute(
        select(Target)
        .join(GachaRoll, Target.id == GachaRoll.target_id)
        .join(GachaSet, GachaRoll.gacha_set_id == GachaSet.id)
        .where(GachaSet.project_id == project_id)
        .distinct()
        .order_by(Target.name)
    )
    targets = list(result.scalars().all())

    return {
        "items": [
            {
                "id": t.id,
                "name": t.name,
            }
            for t in targets
        ]
    }
