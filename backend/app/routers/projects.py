"""
Project router for project management.
Simplified: Owner-based access control.
"""
from fastapi import APIRouter, Depends, HTTPException, Request, status, Query
from fastapi.encoders import jsonable_encoder
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, and_, or_, func
from sqlalchemy.orm import selectinload
from typing import Optional, List, Literal
import json
import math
from datetime import datetime
from pydantic import BaseModel, ValidationError

from app.config import settings
from app.database import get_db
from app.middleware import rate_limit
from app.models.user import User
from app.models.project import Project
from app.models.gacha import GachaSet, GachaRoll, GachaPrize
from app.models.project import Project, ProjectStatus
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
from app.services.roll_store import draw_key_conds as _draw_key_conds
from app.services.project import (
    create_project,
    get_project_by_id,
    get_project_with_counts,
    list_public_projects,
    get_user_projects,
    is_project_owner,
    update_project,
    archive_project,
    unarchive_project,
    list_my_projects,
    project_counts,
    delete_project,
    import_local_payload,
    import_local_project,
)


router = APIRouter()
history_router = APIRouter()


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
    q: Optional[str] = Query(None, max_length=100, description="イベント名・説明で探す"),
    status_filter: Optional[Literal["active", "archived", "all"]] = Query(None, alias="status"),
    sort: Optional[Literal["used", "created", "name"]] = Query(None, description="どれもピン留めを先に"),
    page: int = Query(1, ge=1),
    page_size: Optional[int] = Query(None, ge=1, le=100),
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db)
):
    """
    自分のイベントの一覧。引数が無ければ今と同じ全件（作った順の新しい順）。
    #352: q・status・sort・page/page_size で絞り込み・並べ替え・ページ分け。件数はまとめて数える。
    """
    projects, total = await list_my_projects(
        db, current_user.id, q=q,
        status_filter=None if status_filter == "all" else status_filter,
        sort=sort, page=page, page_size=page_size,
    )
    counts = await project_counts(db, current_user.id, [p.id for p in projects])
    by_status = dict((await db.execute(
        select(Project.status, func.count(Project.id))
        .where(Project.created_by == current_user.id, Project.is_solo == False).group_by(Project.status))).all())  # noqa: E712

    result = []
    for project in projects:
        c = counts.get(project.id, {})
        result.append({
            "id": project.id,
            "name": project.name,
            "description": project.description,
            "status": project.status,
            "is_public": project.is_public,
            "created_at": project.created_at.isoformat(),
            "pinned": bool(project.pinned),
            "last_used_at": project.last_used_at.isoformat() if project.last_used_at else None,
            "target_count": c.get("target_count", 0),
            "file_count": c.get("file_count", 0),
            "gacha_set_count": c.get("gacha_set_count", 0),
        })

    return {
        "projects": result,
        "total": total,
        "page": page,
        "page_size": page_size or total,
        "status_counts": {"active": int(by_status.get("active", 0)), "archived": int(by_status.get("archived", 0))},
    }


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
            detail="イベントが見つかりません"
        )

    project = counts["project"]
    is_owner = await is_project_owner(db, current_user.id, project_id)

    # SECURITY FIX (AUTHZ-VULN-01): Enforce ownership check
    if not is_owner:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="このイベントにアクセスする権限がありません"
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
        is_owner=is_owner,
        pinned=bool(project.pinned),
        last_used_at=project.last_used_at,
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
        allow_search=project_data.allow_search,
        pinned=project_data.pinned,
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
        is_owner=True,
        pinned=bool(project.pinned),
        last_used_at=project.last_used_at,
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

    return {"message": "イベントをアーカイブしました", "status": project.status}


@router.post("/{project_id}/unarchive")
async def unarchive_project_endpoint(
    project_id: int,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db)
):
    """アーカイブから戻す（#352、Owner only）。"""
    project = await unarchive_project(db=db, project_id=project_id, user_id=current_user.id)
    return {"message": "アーカイブから戻しました", "status": project.status}


@router.get("/{project_id}/export")
async def export_project_document(
    project_id: int,
    participants: bool = False,
    records: bool = False,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """イベントを 1 つの JSON に書き出す（既定はひな形だけ。参加者・回した記録は選んだときだけ）。"""
    from app.services.project_io import export_project
    project = await verify_project_access(db, current_user.id, project_id)
    return await export_project(db, project, participants, records)


class ProjectImportBody(BaseModel):
    document: dict
    include_participants: bool = False
    include_records: bool = False


@router.post("/import", status_code=status.HTTP_201_CREATED)
async def import_project_document(
    request: Request,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """書き出したファイルを新しいイベントとして取り込む。景品は自分の景品ライブラリを指すだけ。"""
    await rate_limit.check_rate_limit(
        request,
        settings.IMPORT_RATE_LIMIT_PER_MINUTE,
        "project_import",
        ident=str(current_user.id),
    )

    max_bytes = settings.IMPORT_MAX_BODY_BYTES
    content_length = request.headers.get("content-length")
    if content_length is not None:
        try:
            if int(content_length) > max_bytes:
                raise HTTPException(
                    status_code=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
                    detail="取り込みファイルのサイズが大きすぎます",
                )
        except ValueError:
            pass

    buf = bytearray()
    async for chunk in request.stream():
        if not chunk:
            continue
        if len(buf) + len(chunk) > max_bytes:
            raise HTTPException(
                status_code=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
                detail="取り込みファイルのサイズが大きすぎます",
            )
        buf.extend(chunk)

    try:
        raw = json.loads(buf)
    except (UnicodeDecodeError, json.JSONDecodeError):
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="JSON の形が正しくありません",
        )
    try:
        body = ProjectImportBody.model_validate(raw)
    except ValidationError as exc:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=jsonable_encoder(exc.errors()),
        )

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
    q: Optional[str] = Query(None, description="景品・メンバー・ガチャの名前を含む"),
    draw_mode: Optional[str] = Query(None, description="引き方"),
    date_from: Optional[datetime] = Query(None),
    date_to: Optional[datetime] = Query(None),
    exclude_lose: bool = Query(False),
    include_voided: bool = Query(False, description="取り消した回も出す（印つき）。集計・CSV は出さない側を使う"),
    draw_key: Optional[str] = Query(None, description="1 回の引きだけ（/gacha-history/draws の key、#274）"),
    page: int = Query(1, ge=1),
    page_size: int = Query(50, ge=1, le=200),
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db)
):
    """イベントの引いた記録。配信者だけ。新しい順。"""
    counts = await get_project_with_counts(db, project_id)
    if not counts:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="イベントが見つかりません")
    if not await is_project_owner(db, current_user.id, project_id):
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="このイベントの履歴にアクセスする権限がありません")

    from app.models.gacha import GachaDrawItem
    from app.services import roll_store

    def _conds(R, at):
        # R は GachaRoll（古い形）か GachaDrawItem（新しい形）。at はその時刻の列
        conds = [GachaSet.project_id == project_id]
        conds += _draw_key_conds(draw_key, R, at)
        if target_id:
            conds.append(R.target_id == target_id)
        sids = _ids(gacha_set_ids) + ([gacha_set_id] if gacha_set_id else [])
        if sids:
            conds.append(R.gacha_set_id.in_(sids))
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
            conds.append(at >= date_from)
        if date_to:
            conds.append(at < date_to)
        if exclude_lose:
            conds.append(GachaPrize.is_lose == False)  # noqa: E712
        return conds

    from app.models.gacha import GachaDraw

    def _from(sel, R, at):
        q = (sel.join(GachaSet, R.gacha_set_id == GachaSet.id)
             .join(Target, R.target_id == Target.id)
             .join(GachaPrize, R.gacha_prize_id == GachaPrize.id)
             .where(*_conds(R, at)))
        if R is GachaRoll:
            # 直した古い 1 連 1 行（印つき）は出さない。中身は新しい形の行にある
            return q.where(GachaRoll.voided_at.is_(None))
        q = q.join(GachaDraw, GachaDraw.id == R.draw_id)
        return q if include_voided else q.where(GachaDraw.voided_at.is_(None))

    I = GachaDrawItem
    total = int(await db.scalar(_from(select(func.count(GachaRoll.id)).select_from(GachaRoll), GachaRoll, GachaRoll.rolled_at)) or 0)
    total += int(await db.scalar(_from(select(func.coalesce(func.sum(I.count), 0)).select_from(I), I, I.created_at)) or 0)
    legacy_q = _from(select(GachaRoll.id, GachaRoll.rolled_at).select_from(GachaRoll), GachaRoll, GachaRoll.rolled_at)
    items_q = _from(select(I.draw_id, I.gacha_prize_id, I.is_pity, I.is_free_draw, I.is_comp, I.count, I.created_at).select_from(I), I, I.created_at)
    rolls = await roll_store.page_new_first(db, legacy_q, items_q, (page - 1) * page_size, page_size)
    await roll_store.hydrate(db, rolls, target=True, gacha_set=True)
    # その人が受け取るファイル（割当があれば割当、#383）
    from app.services import prize_override
    own = await prize_override.file_ids_of(db, {(r.target_id, r.gacha_prize_id) for r in rolls})

    # 新しい形の引き: その回の pt（値段×連数・割引込み）と、残高から消費した分（A-3）
    from app.models.listener import ListenerPtEntry
    dids = {r.draw_id for r in rolls if r.draw_index is not None}
    draw_info = {i: (int(pt or 0), int(n or 0)) for i, pt, n in (await db.execute(
        select(GachaDraw.id, GachaDraw.pt_total, GachaDraw.roll_count).where(GachaDraw.id.in_(dids)))).all()} if dids else {}
    used = dict((await db.execute(select(ListenerPtEntry.draw_id, func.sum(-ListenerPtEntry.pt).label("used"))
                                  .where(ListenerPtEntry.draw_id.in_(dids)).group_by(ListenerPtEntry.draw_id))).all()) if dids else {}

    def _draw_extra(roll):
        if roll.draw_index is None or roll.draw_id not in draw_info:
            return {}
        pt, n = draw_info[roll.draw_id]
        return {"draw_pt": pt, "draw_rolls": n, "balance_used": int(used.get(roll.draw_id) or 0)}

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
        "file_id": own.get((roll.target_id, roll.gacha_prize_id), roll.prize.file_id) if roll.prize and not roll.prize.is_lose else None,
        "roll_number": roll.roll_number,
        "rolled_at": roll.rolled_at.isoformat() if roll.rolled_at else None,
        "draw_id": roll.draw_id,
        # 履歴から直す（A-1）の単位: 引きのある物は d<引き>、引きの無い古い 1 行は r<行>
        "draw_ref": f"d{roll.draw_id}" if roll.draw_id is not None else f"r{roll.id}",
        "voided": roll.voided,
        **_draw_extra(roll),
    } for roll in rolls]
    return {"items": items, "total": total, "page": page, "page_size": page_size,
            "pages": math.ceil(total / page_size) if total > 0 else 0}


async def _get_gacha_history_draws(
    db: AsyncSession,
    project_ids: List[int],
    project_names: Optional[dict[int, str]] = None,
    include_project_fields: bool = False,
    listener_id: Optional[int] = None,
    voided_only: bool = False,
    include_summary: bool = False,
    target_id: Optional[int] = Query(None),
    gacha_set_id: Optional[int] = Query(None),
    target_name: Optional[str] = Query(None),
    gacha_set_ids: Optional[str] = Query(None),
    tag_ids: Optional[str] = Query(None),
    q: Optional[str] = Query(None),
    draw_mode: Optional[str] = Query(None),
    date_from: Optional[datetime] = Query(None),
    date_to: Optional[datetime] = Query(None),
    exclude_lose: bool = Query(False),
    include_voided: bool = Query(False),
    page: int = Query(1, ge=1),
    page_size: int = Query(50, ge=1, le=100),
):
    """引いた記録を 1 回の引き 1 行で（#274）。新しい順。絞り込みは /gacha-history と同じで、連数と景品ごとの個数は絞り込んだ後の数。
    引きのある物は key=d<引き>、引きの無い古い 1 連 1 行は同じガチャ・メンバー・時刻の束を 1 回とし key=r<最初の行>。"""
    from sqlalchemy import case, literal
    from sqlalchemy.orm import selectinload
    from app.models.gacha import GachaDraw
    from app.models.listener import ListenerPtEntry
    from app.services import roll_store

    L = roll_store.lines("hist_draws", include_voided=include_voided)
    c = L.c
    conds = [GachaSet.project_id.in_(project_ids)]
    if listener_id is not None:
        conds.append(Target.listener_id == listener_id)
    if voided_only:
        conds.append(c.voided == True)  # noqa: E712
    if target_id:
        conds.append(c.target_id == target_id)
    sids = _ids(gacha_set_ids) + ([gacha_set_id] if gacha_set_id else [])
    if sids:
        conds.append(c.gacha_set_id.in_(sids))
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
        conds.append(c.rolled_at >= date_from)
    if date_to:
        conds.append(c.rolled_at < date_to)
    if exclude_lose:
        conds.append(GachaPrize.is_lose == False)  # noqa: E712

    def joined(sel):
        return (sel.select_from(L).join(GachaSet, c.gacha_set_id == GachaSet.id).join(Target, c.target_id == Target.id)
                .join(GachaPrize, c.gacha_prize_id == GachaPrize.id).where(*conds))

    lat = case((c.draw_id.is_(None), c.rolled_at), else_=None)
    keys = (c.draw_id, c.gacha_set_id, c.target_id, lat)
    at = func.max(c.rolled_at).label("at")
    rid = func.min(c.rid).label("rid")
    voided = func.max(case((c.voided == True, 1), else_=0)) if include_voided else literal(0)  # noqa: E712
    grp = joined(select(c.draw_id, c.gacha_set_id, c.target_id, lat.label("lat"), at, rid, roll_store.total(L).label("n"),
                        func.coalesce(func.sum(c.pt_spent), 0).label("pt"), voided.label("voided"))).group_by(*keys)
    total = int(await db.scalar(select(func.count()).select_from(grp.subquery())) or 0)
    rows = (await db.execute(grp.order_by(at.desc(), rid.desc()).offset((page - 1) * page_size).limit(page_size))).all()

    def gkey(r):
        return ("d", r.draw_id) if r.draw_id is not None else ("r", r.gacha_set_id, r.target_id, r.lat)

    counts: dict = {}
    if rows:
        member = []
        dids = [r.draw_id for r in rows if r.draw_id is not None]
        if dids:
            member.append(c.draw_id.in_(dids))
        for r in rows:
            if r.draw_id is None:
                member.append(and_(*_draw_key_conds(f"r{r.rid}", c, c.rolled_at)))
        pity = func.coalesce(func.sum(case((c.is_pity == True, c.n), else_=0)), 0)  # noqa: E712
        its = (await db.execute(joined(select(c.draw_id, c.gacha_set_id, c.target_id, lat.label("lat"), c.gacha_prize_id,
                                                roll_store.total(L).label("n"), pity.label("pity")))
                                .where(or_(*member)).group_by(*keys, c.gacha_prize_id))).all()
        for it in its:
            counts.setdefault(gkey(it), []).append((it.gacha_prize_id, int(it.n), int(it.pity)))

    pids = {p for v in counts.values() for p, _, _ in v}
    prizes = {p.id: p for p in (await db.scalars(select(GachaPrize).options(selectinload(GachaPrize.tag)).where(GachaPrize.id.in_(pids)))).all()} if pids else {}
    tmap = {t.id: t for t in (await db.scalars(select(Target).where(Target.id.in_({r.target_id for r in rows})))).all()} if rows else {}
    smap = {g.id: g for g in (await db.scalars(select(GachaSet).where(GachaSet.id.in_({r.gacha_set_id for r in rows})))).all()} if rows else {}
    dids = [r.draw_id for r in rows if r.draw_id is not None]
    dinfo = {i: (pt, n) for i, pt, n in (await db.execute(select(GachaDraw.id, GachaDraw.pt_total, GachaDraw.roll_count).where(GachaDraw.id.in_(dids)))).all()} if dids else {}
    used = dict((await db.execute(select(ListenerPtEntry.draw_id, func.sum(-ListenerPtEntry.pt))
                                  .where(ListenerPtEntry.draw_id.in_(dids)).group_by(ListenerPtEntry.draw_id))).all()) if dids else {}

    def _item(p_id, n, pity):
        p = prizes.get(p_id)
        tag = p.tag if p is not None else None
        return {"prize_id": p_id, "prize_name": p.name if p else None, "is_lose": bool(p and p.is_lose),
                "tag": {"id": tag.id, "name": tag.name, "color": tag.color, "sort_order": tag.sort_order} if tag is not None and not (p and p.is_lose) else None,
                "count": n, "pity_count": pity}

    def _rank(it):
        # レアリティの高い順（sort_order の大きい順）、レアリティ無しの当たり、ハズレの順。同じなら多い順
        return (2 if it["is_lose"] else 1 if it["tag"] is None else 0, -(it["tag"]["sort_order"] if it["tag"] else 0), -it["count"])

    def _name(t):
        if t is None:
            return None
        return t.archived_name if t.is_archived and t.archived_name else t.name

    out = []
    for r in rows:
        t, g = tmap.get(r.target_id), smap.get(r.gacha_set_id)
        key = f"d{r.draw_id}" if r.draw_id is not None else f"r{r.rid}"
        pt_total, roll_count = dinfo.get(r.draw_id, (None, None))
        items = sorted((_item(*x) for x in counts.get(gkey(r), [])), key=_rank)
        out.append({
            "key": key,
            # 直す単位（A-1）: 引きは d<引き>。引きの無い古い行は 1 連だけの束なら r<行>、複数なら 1 連ずつの中で直す
            "draw_ref": key if r.draw_id is not None or int(r.n) == 1 else None,
            "at": r.at.isoformat() if hasattr(r.at, "isoformat") else r.at,
            "target_id": r.target_id, "target_name": _name(t), "target_archived": bool(t and t.is_archived),
            "gacha_set_id": r.gacha_set_id, "gacha_set_name": g.name if g else None,
            "rolls": int(r.n), "draw_rolls": int(roll_count) if roll_count is not None else None,
            "pt": int(pt_total) if pt_total is not None else int(r.pt or 0),
            "balance_used": int(used.get(r.draw_id) or 0) if r.draw_id is not None else 0,
            "voided": bool(r.voided),
            "items": items,
        })
        if include_project_fields and project_names is not None:
            project = smap.get(r.gacha_set_id)
            out[-1]["project_id"] = project.project_id if project else None
            out[-1]["project_name"] = project_names.get(project.project_id) if project else None
    result = {"items": out, "total": total, "page": page, "page_size": page_size,
              "pages": math.ceil(total / page_size) if total > 0 else 0}
    if include_summary:
        grouped = grp.subquery()
        summary = (await db.execute(select(
            func.count().label("draw_count"),
            func.coalesce(func.sum(grouped.c.n), 0).label("roll_count"),
            func.coalesce(func.sum(grouped.c.pt), 0).label("pt_total"),
        ).select_from(grouped))).one()
        result["summary"] = {
            "draw_count": int(summary.draw_count),
            "roll_count": int(summary.roll_count),
            "pt_total": int(summary.pt_total),
        }
    return result


@router.get("/{project_id}/gacha-history/draws")
async def get_project_gacha_history_draws(
    project_id: int,
    target_id: Optional[int] = Query(None),
    gacha_set_id: Optional[int] = Query(None),
    target_name: Optional[str] = Query(None),
    gacha_set_ids: Optional[str] = Query(None),
    tag_ids: Optional[str] = Query(None),
    q: Optional[str] = Query(None),
    draw_mode: Optional[str] = Query(None),
    date_from: Optional[datetime] = Query(None),
    date_to: Optional[datetime] = Query(None),
    exclude_lose: bool = Query(False),
    include_voided: bool = Query(False),
    page: int = Query(1, ge=1),
    page_size: int = Query(50, ge=1, le=100),
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db)
):
    """引いた記録を 1 回の引き 1 行で（#274）。新しい順。絞り込みは /gacha-history と同じで、連数と景品ごとの個数は絞り込んだ後の数。
    引きのある物は key=d<引き>、引きの無い古い 1 連 1 行は同じガチャ・メンバー・時刻の束を 1 回とし key=r<最初の行>。"""
    if not await get_project_with_counts(db, project_id):
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="イベントが見つかりません")
    if not await is_project_owner(db, current_user.id, project_id):
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="このイベントの履歴にアクセスする権限がありません")
    return await _get_gacha_history_draws(
        db, [project_id], target_id=target_id, gacha_set_id=gacha_set_id,
        target_name=target_name, gacha_set_ids=gacha_set_ids, tag_ids=tag_ids, q=q,
        draw_mode=draw_mode, date_from=date_from, date_to=date_to,
        exclude_lose=exclude_lose, include_voided=include_voided,
        page=page, page_size=page_size,
    )


@history_router.get("/gacha-history/draws")
async def get_global_gacha_history_draws(
    project_id: Optional[int] = Query(None),
    listener_id: Optional[int] = Query(None),
    state: Optional[str] = Query(None, pattern="^(all|live|voided)$"),
    target_id: Optional[int] = Query(None),
    gacha_set_id: Optional[int] = Query(None),
    target_name: Optional[str] = Query(None),
    gacha_set_ids: Optional[str] = Query(None),
    tag_ids: Optional[str] = Query(None),
    q: Optional[str] = Query(None),
    draw_mode: Optional[str] = Query(None),
    date_from: Optional[datetime] = Query(None),
    date_to: Optional[datetime] = Query(None),
    exclude_lose: bool = Query(False),
    include_voided: bool = Query(False),
    page: int = Query(1, ge=1),
    page_size: int = Query(50, ge=1, le=100),
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db)
):
    """ログイン中の配信者の、アーカイブしていない全イベントの抽選履歴を 1 回の引き 1 行で返す。

    state を指定した場合は include_voided より優先される（live=取り消し以外、voided=取り消しのみ、all=全件）。
    """
    project_rows = (await db.execute(select(Project.id, Project.name).where(
        Project.created_by == current_user.id,
        Project.status == ProjectStatus.ACTIVE.value,
    ).order_by(Project.id))).all()
    project_names = {row.id: row.name for row in project_rows}
    if project_id is not None and project_id not in project_names:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="イベントが見つかりません")
    effective_project_ids = [project_id] if project_id is not None else list(project_names)
    if state == "voided":
        include_voided = True
        voided_only = True
    elif state == "live":
        include_voided = False
        voided_only = False
    elif state == "all":
        include_voided = True
        voided_only = False
    else:
        voided_only = False
    return await _get_gacha_history_draws(
        db, effective_project_ids, project_names, include_project_fields=True,
        listener_id=listener_id, voided_only=voided_only, include_summary=True,
        target_id=target_id, gacha_set_id=gacha_set_id, target_name=target_name,
        gacha_set_ids=gacha_set_ids, tag_ids=tag_ids, q=q, draw_mode=draw_mode,
        date_from=date_from, date_to=date_to, exclude_lose=exclude_lose,
        include_voided=include_voided, page=page, page_size=page_size,
    )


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
            detail="イベントが見つかりません"
        )

    # SECURITY FIX: Enforce ownership check
    if not await is_project_owner(db, current_user.id, project_id):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="このイベントにアクセスする権限がありません"
        )

    # Get all gacha sets for this project
    result = await db.execute(
        select(GachaSet)
        .where(GachaSet.project_id == project_id)
        .order_by(GachaSet.sort_order, GachaSet.id)
    )
    gacha_sets = list(result.scalars().all())
    from app.services import roll_store
    counts = await roll_store.set_roll_counts(db, [gs.id for gs in gacha_sets])

    return {
        "items": [
            {
                "id": gs.id,
                "name": gs.name,
                "status": gs.status,
                "roll_count": counts.get(gs.id, 0),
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
            detail="イベントが見つかりません"
        )

    # SECURITY FIX: Enforce ownership check
    if not await is_project_owner(db, current_user.id, project_id):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="このイベントにアクセスする権限がありません"
        )

    # Get targets that have rolls in this project
    from app.services import roll_store
    L = roll_store.lines()
    # 列を id・name だけにして DISTINCT する（Target には JSON の列 common_files があり、
    # Postgres は json の等しさを比べられず 500 になっていた）
    result = await db.execute(
        select(Target.id, Target.name)
        .join(L, Target.id == L.c.target_id)
        .join(GachaSet, L.c.gacha_set_id == GachaSet.id)
        .where(GachaSet.project_id == project_id)
        .distinct()
        .order_by(Target.name)
    )
    targets = list(result.all())

    return {
        "items": [
            {
                "id": t.id,
                "name": t.name,
            }
            for t in targets
        ]
    }
