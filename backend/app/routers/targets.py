"""
Target router for managing gacha recipients.
"""
from fastapi import APIRouter, Depends, HTTPException, Query, status, Request, Response
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession
from app.models.target import Target
from app.models.listener import Listener
from typing import List, Optional

from app.database import get_db
from app.models.user import User
from app.routers.auth import get_current_user
from app.schemas.target import (
    TargetCreate,
    TargetUpdate,
    TargetResponse,
    TargetListResponse,
    TargetDLPageResponse,
    TargetDLFileResponse,
    TargetDLTextEntryResponse,
    TargetDLPendingResponse,
    CommonFileAdd,
    CommonFileRemove,
)
from app.services.target import (
    get_project_targets,
    get_project_target_prize_stats,
    get_target_by_id,
    create_target,
    update_target_name,
    archive_target,
    rotate_target_dl_token,
    get_target_prize_stats,
    get_project_target_pt_totals,
    get_target_dl_page_data,
    add_common_file_to_target,
    remove_common_file_from_target,
)
from app.services.project import is_project_owner
from app.utils.short_code import share_path

router = APIRouter()


# ============== Target CRUD Endpoints ==============

@router.post("/projects/{project_id}/targets", response_model=TargetResponse, status_code=status.HTTP_201_CREATED)
async def create_new_target(
    project_id: int,
    target_data: TargetCreate,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db)
):
    """
    Create a new target (Project Owner only).
    """
    if not await is_project_owner(db, current_user.id, project_id):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="この操作にはイベントオーナー権限が必要です"
        )

    channel_id = guild_id = None
    if target_data.discord is not None:
        # 名前の重複を先に確かめる（作れないリスナーのためにチャンネルだけ残さない）
        if target_data.listener_id is None:
            from app.services.target import ensure_name_free
            await ensure_name_free(db, project_id, target_data.name)
        from app.routers.discord_bot import channel_for_new_target
        channel_id, guild_id = await channel_for_new_target(db, project_id, target_data.name, target_data.discord)

    target = await create_target(
        db=db,
        project_id=project_id,
        name=target_data.name,
        listener_id=target_data.listener_id,
    )
    lis = await db.get(Listener, target.listener_id) if target.listener_id else None
    if channel_id and lis is not None:
        from app.services.discord_guilds import set_channel
        await set_channel(db, lis.id, guild_id, channel_id)
        await db.commit()
        await db.refresh(target)
    out_channel = (await _channels_in_project(db, project_id, [lis.id])).get(lis.id) if lis is not None else None

    # Build DL URL
    dl_url = f"/dl/{target.dl_token}"

    return TargetResponse(
        id=target.id,
        project_id=target.project_id,
        name=target.name,
        dl_token=target.dl_token,
        share_url=None if target.is_archived else share_path(target.short_code),
        dl_url=dl_url,
        is_archived=target.is_archived,
        archived_at=target.archived_at,
        archived_name=target.archived_name,
        created_at=target.created_at,
        updated_at=target.updated_at,
        prize_count=0,
        file_count=0,
        discord_channel_id=out_channel,
        listener_id=target.listener_id,
    )


async def _channels_in_project(db: AsyncSession, project_id: int, lids: list) -> dict:
    """メンバー → このイベントが結果を送るサーバーでの送り先チャンネル（2026-11-23 案 A）。"""
    from app.models.project import Project
    from app.models.user import User
    from app.services import discord_guilds
    p = await db.get(Project, project_id)
    u = await db.get(User, p.created_by) if p is not None else None
    gid = await discord_guilds.send_guild(db, p, u) if u is not None and lids else None
    if not gid:
        return {}
    return {lid: m[gid].channel_id for lid, m in (await discord_guilds.channels_of(db, lids)).items() if gid in m}


async def _stock_prize_counts(db: AsyncSession, project_id: int) -> dict:
    """人ごとの、在庫を数える景品（ファイルの stock_quantity が有る当たり）の個数（#276）。取り消した回は数えない。"""
    from sqlalchemy import func
    from app.models.file import File
    from app.models.gacha import GachaPrize, GachaSet
    from app.services import roll_store
    L = roll_store.lines("stock_wins", cols=("gacha_set_id", "target_id", "gacha_prize_id"))
    rows = await db.execute(
        select(L.c.target_id, roll_store.total(L)).select_from(L)
        .join(GachaSet, L.c.gacha_set_id == GachaSet.id).join(GachaPrize, L.c.gacha_prize_id == GachaPrize.id)
        .join(File, GachaPrize.file_id == File.id)
        .where(GachaSet.project_id == project_id, GachaPrize.is_lose == False, File.stock_quantity.isnot(None))  # noqa: E712
        .group_by(L.c.target_id))
    return {int(t): int(n) for t, n in rows.all()}


@router.get("/projects/{project_id}/targets", response_model=TargetListResponse)
async def list_targets(
    project_id: int,
    include_archived: bool = False,
    q: str | None = Query(None),
    page: int | None = Query(None, ge=1),
    page_size: int = Query(50, ge=1, le=100),
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db)
):
    """
    List all targets for a project.
    """
    if not await is_project_owner(db, current_user.id, project_id):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="この操作にはイベントオーナー権限が必要です"
        )

    filters = [Target.project_id == project_id]
    if not include_archived:
        filters.append(Target.is_archived == False)  # noqa: E712
    if q and q.strip():
        filters.append(Target.name.ilike(f"%{q.strip()}%"))
    total = int(await db.scalar(select(func.count(Target.id)).where(*filters)) or 0)
    target_query = select(Target).where(*filters).order_by(Target.created_at, Target.id)
    if page is not None:
        target_query = target_query.offset((page - 1) * page_size).limit(page_size)
    targets = list((await db.scalars(target_query)).all())
    lids = [t.listener_id for t in targets if t.listener_id]
    channel_by_listener = await _channels_in_project(db, project_id, lids)
    total_pt_spent_by_target = await get_project_target_pt_totals(db, project_id)
    stock_wins = await _stock_prize_counts(db, project_id)
    prize_stats_by_target = await get_project_target_prize_stats(db, project_id, [t.id for t in targets])
    if targets and not prize_stats_by_target:
        representative_stats = await get_target_prize_stats(db, targets[0].id)
        prize_stats_by_target = {t.id: representative_stats for t in targets}

    items = []
    for t in targets:
        stats = prize_stats_by_target.get(t.id, {"prize_count": 0, "file_count": 0, "file_ids": []})
        dl_url = f"/dl/{t.dl_token}" if not t.is_archived else None

        items.append(TargetResponse(
            id=t.id,
            project_id=t.project_id,
            name=t.name,
            dl_token=t.dl_token,
            share_url=None if t.is_archived else share_path(t.short_code),
            dl_url=dl_url,
            is_archived=t.is_archived,
            archived_at=t.archived_at,
            archived_name=t.archived_name,
            receive_last_opened_at=t.receive_last_opened_at,
            created_at=t.created_at,
            updated_at=t.updated_at,
            prize_count=stats["prize_count"],
            file_count=stats["file_count"],
            total_pt_spent=total_pt_spent_by_target.get(t.id, 0),
            discord_channel_id=channel_by_listener.get(t.listener_id),
            listener_id=t.listener_id,
            stock_prize_count=stock_wins.get(t.id, 0),
        ))

    return TargetListResponse(items=items, total=total)


@router.patch("/projects/{project_id}/targets/{target_id}", response_model=TargetResponse)
async def update_target(
    project_id: int,
    target_id: int,
    target_data: TargetUpdate,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db)
):
    """
    Update a target's name (Project Owner only).
    """
    if not await is_project_owner(db, current_user.id, project_id):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="この操作にはイベントオーナー権限が必要です"
        )

    # SECURITY FIX (AUTHZ-VULN-04): Validate target belongs to the specified project
    target = await update_target_name(db, target_id, target_data.name, project_id)

    stats = await get_target_prize_stats(db, target.id)
    dl_url = f"/dl/{target.dl_token}" if not target.is_archived else None

    return TargetResponse(
        id=target.id,
        project_id=target.project_id,
        name=target.name,
        dl_token=target.dl_token,
        share_url=None if target.is_archived else share_path(target.short_code),
        dl_url=dl_url,
        is_archived=target.is_archived,
        archived_at=target.archived_at,
        archived_name=target.archived_name,
        created_at=target.created_at,
        updated_at=target.updated_at,
        prize_count=stats["prize_count"],
        file_count=stats["file_count"],
        listener_id=target.listener_id,
    )


@router.delete("/projects/{project_id}/targets/{target_id}")
async def delete_target(
    project_id: int,
    target_id: int,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db)
):
    """
    Archive a target (soft delete) (Project Owner only).
    """
    if not await is_project_owner(db, current_user.id, project_id):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="この操作にはイベントオーナー権限が必要です"
        )

    # SECURITY FIX (AUTHZ-VULN-04): Validate target belongs to the specified project
    target = await archive_target(db, target_id, project_id)

    return {
        "message": "対象者をアーカイブしました",
        "archived_name": target.archived_name,
        "original_name_available": True
    }


@router.post("/projects/{project_id}/targets/{target_id}/rotate-token", response_model=TargetResponse)
async def rotate_token(
    project_id: int,
    target_id: int,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db)
):
    """
    Rotate the download token for a target (Project Owner only).
    """
    if not await is_project_owner(db, current_user.id, project_id):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="この操作にはイベントオーナー権限が必要です"
        )

    # SECURITY FIX (AUTHZ-VULN-04): Validate target belongs to the specified project
    target = await rotate_target_dl_token(db, target_id, project_id)

    stats = await get_target_prize_stats(db, target.id)

    return TargetResponse(
        id=target.id,
        project_id=target.project_id,
        name=target.name,
        dl_token=target.dl_token,
        share_url=None if target.is_archived else share_path(target.short_code),
        dl_url=f"/dl/{target.dl_token}",
        is_archived=target.is_archived,
        archived_at=target.archived_at,
        archived_name=target.archived_name,
        created_at=target.created_at,
        updated_at=target.updated_at,
        prize_count=stats["prize_count"],
        file_count=stats["file_count"],
        listener_id=target.listener_id,
    )


@router.get("/projects/{project_id}/targets/{target_id}/prizes.zip")
async def download_member_prizes(
    project_id: int,
    target_id: int,
    gacha_set_id: Optional[int] = Query(None),
    draw: Optional[str] = Query(None, pattern=r"^[dr][0-9]+$"),
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db)
):
    """配信者がメンバー 1 人分の景品を ZIP で保存する（#387）。範囲は全部・ガチャ別（gacha_set_id）・1 回の引き別
    （draw、履歴と同じ d<引き>・r<行>）。イベントの持ち主だけ。他人のイベント・他のイベントのメンバーは 404。
    受け取りリンクは出さず、メンバーの受け取り済みの印も付けない。受け取りページと同じくストリームで流す。"""
    import urllib.parse
    from fastapi.responses import StreamingResponse
    from app.services.download import get_files_for_target
    from app.utils.zip_generator import generate_zip_stream

    if gacha_set_id is not None and draw is not None:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail="範囲は 1 つだけ選んでください")
    if not await is_project_owner(db, current_user.id, project_id):
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="イベントが見つかりません")
    target = await db.get(Target, target_id)
    if not target or target.project_id != project_id:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="メンバーが見つかりません")
    files = await get_files_for_target(db, target.id, gacha_set_id=gacha_set_id, draw=draw)
    if not files:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="保存する景品がありません")

    name = target.archived_name if target.is_archived and target.archived_name else target.name
    part = f"_{draw}" if draw else f"_set{gacha_set_id}" if gacha_set_id is not None else ""
    filename = urllib.parse.quote(f"{name}{part}_prizes.zip")
    return StreamingResponse(
        generate_zip_stream(files),
        media_type="application/zip",
        headers={"Content-Disposition": f"attachment; filename*=UTF-8''{filename}"},
    )


# ============== Public DL Page Endpoint ==============

@router.get("/dl/{dl_token}", response_model=TargetDLPageResponse)
async def get_target_dl_page(
    dl_token: str,
    db: AsyncSession = Depends(get_db)
):
    """
    Get target's download page (public, no auth required).
    Shows all files won by this target plus any common files added directly.
    """
    data = await get_target_dl_page_data(db, dl_token)

    files = [
        TargetDLFileResponse(
            id=f["id"],
            original_name=f["original_name"],
            file_size=f["file_size"],
            mime_type=f["mime_type"],
            item_kind=f.get("item_kind"),
            won_at=f.get("won_at"),
            gacha_set_name=f.get("gacha_set_name"),
            gacha_set_id=f.get("gacha_set_id"),
            tag_id=f.get("tag_id"),
            tag_name=f.get("tag_name"),
            tag_color=f.get("tag_color"),
            is_common=f.get("is_common", False),
            added_at=f.get("added_at"),
            transcript=f.get("transcript"),
            has_caption=bool(f.get("has_caption", False)),
            caption_lang=f.get("caption_lang"),
        )
        for f in data["files"]
    ]

    text_entries = [
        TargetDLTextEntryResponse(
            id=t["id"],
            original_name=t["original_name"],
            text_content=t["text_content"] or "",
            won_at=t.get("won_at"),
            gacha_set_name=t.get("gacha_set_name"),
            gacha_set_id=t.get("gacha_set_id"),
            tag_id=t.get("tag_id"),
            tag_name=t.get("tag_name"),
            tag_color=t.get("tag_color"),
            is_common=t.get("is_common", False),
            added_at=t.get("added_at"),
        )
        for t in data.get("text_entries", [])
    ]

    common_files = [
        TargetDLFileResponse(
            id=f["id"],
            original_name=f["original_name"],
            file_size=f["file_size"],
            mime_type=f["mime_type"],
            item_kind=f.get("item_kind"),
            won_at=f.get("won_at"),
            gacha_set_name=f.get("gacha_set_name"),
            gacha_set_id=f.get("gacha_set_id"),
            tag_id=f.get("tag_id"),
            tag_name=f.get("tag_name"),
            tag_color=f.get("tag_color"),
            is_common=True,
            added_at=f.get("added_at"),
            transcript=f.get("transcript"),
            has_caption=bool(f.get("has_caption", False)),
            caption_lang=f.get("caption_lang"),
        )
        for f in data.get("common_files", [])
    ]

    common_text_entries = [
        TargetDLTextEntryResponse(
            id=t["id"],
            original_name=t["original_name"],
            text_content=t["text_content"] or "",
            won_at=t.get("won_at"),
            gacha_set_name=t.get("gacha_set_name"),
            gacha_set_id=t.get("gacha_set_id"),
            tag_id=t.get("tag_id"),
            tag_name=t.get("tag_name"),
            tag_color=t.get("tag_color"),
            is_common=True,
            added_at=t.get("added_at"),
        )
        for t in data.get("common_text_entries", [])
    ]

    pending_entries = [
        TargetDLPendingResponse(**{k: t.get(k) for k in TargetDLPendingResponse.model_fields})
        for t in data.get("pending_entries", [])
    ]

    return TargetDLPageResponse(
        target_name=data["target_name"],
        is_archived=data["is_archived"],
        files=files,
        text_entries=text_entries,
        pending_entries=pending_entries,
        common_files=common_files,
        common_text_entries=common_text_entries,
        total_files=data["total_files"],
        total_size=data["total_size"],
        rates=await _rates_for(db, {x.gacha_set_id for x in files + text_entries + pending_entries if x.gacha_set_id}),
    )


async def _rates_for(db: AsyncSession, set_ids: set) -> list:
    """受け取りページの排出率。配信者が show_rates にしたガチャだけ（#109）。等級は上から、合計 100%。"""
    if not set_ids:
        return []
    from sqlalchemy import select
    from sqlalchemy.orm import selectinload
    from app.models.gacha import GachaPrize, GachaSet, in_display_order
    from app.services.probability_service import calculate_prize_probabilities

    sets = (await db.scalars(
        select(GachaSet).options(selectinload(GachaSet.prizes).selectinload(GachaPrize.tag))
        .where(GachaSet.id.in_(set_ids), GachaSet.show_rates.is_(True))
    )).all()
    out = []
    for gs in sets:
        prizes = list(gs.prizes or [])
        tags = {p.tag.id: p.tag for p in prizes if p.tag is not None}
        prob = calculate_prize_probabilities(gs, prizes, tags)
        # 表示順（#275）を持つガチャは、等級の中を表示順で並べる。無ければ今まで通り確率の高い順
        shown = {p.id: i for i, p in enumerate(in_display_order(prizes))} if any(p.sort_order is not None for p in prizes) else None
        rows, by_tag = [], {}
        for p in prizes:
            pct = round(float(prob.get(p.id, 0)) * 100, 3)
            tag = p.tag if not p.is_lose else None
            rows.append({"name": p.name, "tag_name": tag.name if tag else None, "tag_color": tag.color if tag else None,
                         "is_lose": p.is_lose, "is_pickup": bool(p.is_pickup), "percent": pct, "_order": (tag.sort_order if tag else (-2 if p.is_lose else -1)),
                         "_shown": shown[p.id] if shown else 0})
            key = tag.name if tag else ("ハズレ" if p.is_lose else None)
            if key:
                t = by_tag.setdefault(key, {"name": key, "color": tag.color if tag else None, "percent": 0.0, "_order": rows[-1]["_order"]})
                t["percent"] = round(t["percent"] + pct, 3)
        rows.sort(key=lambda r: (-r["_order"], r["_shown"], -r["percent"], r["name"]))
        tag_rows = sorted(by_tag.values(), key=lambda t: -t["_order"])
        for r in rows + tag_rows:
            r.pop("_order", None)
            r.pop("_shown", None)
        out.append({"gacha_set_id": gs.id, "tags": tag_rows, "prizes": rows})
    return out


# ============== Common File Management Endpoints ==============

@router.post("/projects/{project_id}/targets/{target_id}/common-files", response_model=TargetResponse)
async def add_common_file(
    project_id: int,
    target_id: int,
    data: CommonFileAdd,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db)
):
    """
    Add a file to target's common files (Project Owner only).
    This file will appear in a "Common" group on the target's DL page.
    """
    if not await is_project_owner(db, current_user.id, project_id):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="この操作にはイベントオーナー権限が必要です"
        )

    target = await add_common_file_to_target(db, target_id, data.file_id, project_id)
    stats = await get_target_prize_stats(db, target.id)

    return TargetResponse(
        id=target.id,
        project_id=target.project_id,
        name=target.name,
        dl_token=target.dl_token,
        share_url=None if target.is_archived else share_path(target.short_code),
        dl_url=f"/dl/{target.dl_token}" if not target.is_archived else None,
        is_archived=target.is_archived,
        archived_at=target.archived_at,
        archived_name=target.archived_name,
        created_at=target.created_at,
        updated_at=target.updated_at,
        prize_count=stats["prize_count"],
        file_count=stats["file_count"]
    )


@router.delete("/projects/{project_id}/targets/{target_id}/common-files", response_model=TargetResponse)
async def remove_common_file(
    project_id: int,
    target_id: int,
    data: CommonFileRemove,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db)
):
    """
    Remove a file from target's common files (Project Owner only).
    """
    if not await is_project_owner(db, current_user.id, project_id):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="この操作にはイベントオーナー権限が必要です"
        )

    target = await remove_common_file_from_target(db, target_id, data.file_id, project_id)
    stats = await get_target_prize_stats(db, target.id)

    return TargetResponse(
        id=target.id,
        project_id=target.project_id,
        name=target.name,
        dl_token=target.dl_token,
        share_url=None if target.is_archived else share_path(target.short_code),
        dl_url=f"/dl/{target.dl_token}" if not target.is_archived else None,
        is_archived=target.is_archived,
        archived_at=target.archived_at,
        archived_name=target.archived_name,
        created_at=target.created_at,
        updated_at=target.updated_at,
        prize_count=stats["prize_count"],
        file_count=stats["file_count"]
    )

