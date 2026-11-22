"""
Project router for project management.
Simplified: Owner-based access control.
"""
from fastapi import APIRouter, Depends, HTTPException, status, Query
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, and_, or_, func
from sqlalchemy.orm import selectinload
from typing import Optional, List
import math
from datetime import datetime
from pydantic import BaseModel

from app.database import get_db
from app.models.user import User
from app.models.gacha import GachaSet, GachaRoll, GachaPrize
from app.models.target import Target
from app.routers.auth import get_current_user
from app.schemas.project import (
    ProjectCreate,
    ProjectResponse,
    ProjectListResponse,
    ProjectUpdate,
)
from app.schemas.project import LocalImportPayload
from app.schemas.project import LocalProjectImportPayload
from app.services.project import verify_project_access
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
    import_local_payload,
    import_local_project,
)


router = APIRouter()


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
        password=None,  # 閲覧パスワードは外した（D12）。送られても保存しない、既存の値は消さない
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
        password=None,  # 閲覧パスワードは外した（D12）。送られても保存しない、既存の値は消さない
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


@router.get("/{project_id}/export")
async def export_project_document(
    project_id: int,
    participants: bool = False,
    records: bool = False,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """プロジェクトを 1 つの JSON に書き出す（既定はひな形だけ。参加者・回した記録は選んだときだけ）。"""
    from app.services.project_io import export_project
    project = await verify_project_access(db, current_user.id, project_id)
    return await export_project(db, project, participants, records)


class ProjectImportBody(BaseModel):
    document: dict
    include_participants: bool = False
    include_records: bool = False


@router.post("/import", status_code=status.HTTP_201_CREATED)
async def import_project_document(
    body: ProjectImportBody,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """書き出したファイルを新しいプロジェクトとして取り込む。景品は自分の景品ライブラリを指すだけ。"""
    from app.services.project_io import import_project
    return await import_project(db, current_user.id, body.document, body.include_participants, body.include_records)


@router.post("/import/local", status_code=status.HTTP_201_CREATED)
async def import_local_project_document(
    payload: LocalProjectImportPayload,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    return await import_local_project(db, current_user.id, payload)


@router.post("/{project_id}/import/local", status_code=status.HTTP_201_CREATED)
async def import_local_document(
    project_id: int,
    payload: LocalImportPayload,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    return await import_local_payload(db, current_user.id, project_id, payload)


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

def _ids(v: Optional[str]) -> list:
    return [int(x) for x in (v or "").split(",") if x.strip().isdigit()]


@router.get("/{project_id}/gacha-history")
async def get_project_gacha_history(
    project_id: int,
    target_id: Optional[int] = Query(None, description="対象者IDでフィルタ"),
    gacha_set_id: Optional[int] = Query(None, description="ガチャセットIDでフィルタ"),
    target_name: Optional[str] = Query(None, description="対象者名で検索"),
    # 今の本番と同じ絞り込み（D13、2026-11-21 設計案）
    gacha_set_ids: Optional[str] = Query(None, description="ガチャ（複数、カンマ区切り）"),
    tag_ids: Optional[str] = Query(None, description="レアリティ（複数、カンマ区切り）"),
    q: Optional[str] = Query(None, description="景品・リスナー・ガチャの名前を含む"),
    draw_mode: Optional[str] = Query(None, description="引き方"),
    date_from: Optional[datetime] = Query(None),
    date_to: Optional[datetime] = Query(None),
    exclude_lose: bool = Query(False),
    page: int = Query(1, ge=1),
    page_size: int = Query(50, ge=1, le=200),
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db)
):
    """プロジェクトの引いた記録。配信者だけ。新しい順。"""
    counts = await get_project_with_counts(db, project_id)
    if not counts:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="プロジェクトが見つかりません")
    if not await is_project_owner(db, current_user.id, project_id):
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="このプロジェクトの履歴にアクセスする権限がありません")

    conds = [GachaSet.project_id == project_id]
    if target_id:
        conds.append(GachaRoll.target_id == target_id)
    sids = _ids(gacha_set_ids) + ([gacha_set_id] if gacha_set_id else [])
    if sids:
        conds.append(GachaRoll.gacha_set_id.in_(sids))
    if target_name:
        conds.append(or_(Target.name.ilike(f"%{target_name}%"), Target.archived_name.ilike(f"%{target_name}%")))
    tids = _ids(tag_ids)
    if tids:
        conds.append(GachaPrize.tag_id.in_(tids))
    if q and q.strip():
        like = f"%{q.strip()}%"
        conds.append(or_(GachaPrize.name.ilike(like), Target.name.ilike(like), Target.archived_name.ilike(like), GachaSet.name.ilike(like)))
    if draw_mode:
        conds.append(GachaSet.draw_mode == draw_mode)
    if date_from:
        conds.append(GachaRoll.rolled_at >= date_from)
    if date_to:
        conds.append(GachaRoll.rolled_at < date_to)
    if exclude_lose:
        conds.append(GachaPrize.is_lose == False)  # noqa: E712

    def _from(sel):
        return (sel.join(GachaSet, GachaRoll.gacha_set_id == GachaSet.id)
                .join(Target, GachaRoll.target_id == Target.id)
                .join(GachaPrize, GachaRoll.gacha_prize_id == GachaPrize.id)
                .where(*conds))

    total = int(await db.scalar(_from(select(func.count(GachaRoll.id)))) or 0)
    query = _from(select(GachaRoll).options(selectinload(GachaRoll.target), selectinload(GachaRoll.gacha_set), selectinload(GachaRoll.prize)))
    query = query.order_by(GachaRoll.rolled_at.desc(), GachaRoll.id.desc()).offset((page - 1) * page_size).limit(page_size)
    rolls = list((await db.execute(query)).scalars().all())

    def _name(t):
        # アーカイブした人は書き換え前の名前で出す（#131）
        if t is None:
            return None
        return t.archived_name if t.is_archived and t.archived_name else t.name

    items = [{
        "id": roll.id,
        "target_id": roll.target_id,
        "target_name": _name(roll.target),
        "target_archived": bool(roll.target and roll.target.is_archived),
        "gacha_set_id": roll.gacha_set_id,
        "gacha_set_name": roll.gacha_set.name if roll.gacha_set else None,
        "prize_id": roll.gacha_prize_id,
        "prize_name": roll.prize.name if roll.prize else None,
        "is_lose": roll.prize.is_lose if roll.prize else False,
        "is_pity": bool(roll.is_pity),
        "file_id": roll.prize.file_id if roll.prize and not roll.prize.is_lose else None,
        "roll_number": roll.roll_number,
        "rolled_at": roll.rolled_at.isoformat() if roll.rolled_at else None,
    } for roll in rolls]
    return {"items": items, "total": total, "page": page, "page_size": page_size,
            "pages": math.ceil(total / page_size) if total > 0 else 0}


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
