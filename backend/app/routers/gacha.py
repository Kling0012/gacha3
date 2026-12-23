"""
Gacha router for gacha set management and rolling.
"""
from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, Query as FastAPIQuery, status
from fastapi.responses import JSONResponse
from app.services import discord, gacha_import, roll_store
from app.services import discord_bot
from app.services import watch
from sqlalchemy import case, func, select, update
from datetime import datetime, timezone
from sqlalchemy.ext.asyncio import AsyncSession
from typing import List, Optional, Union
from sqlalchemy.orm import selectinload

from app.database import get_db
from app.models.user import User
from app.routers.auth import get_current_user
from app.schemas.gacha import (
    GachaTestRollRequest,
    GachaSetCreate,
    GachaSetUpdate,
    GachaSetResponse,
    GachaSetListResponse,
    GachaSetSummaryResponse,
    GachaSetSummaryListResponse,
    GachaSetCopySourceListResponse,
    GachaSetBulkRequest,
    GachaSetImportRequest,
    GachaSetOrderRequest,
    GachaPrizeBulkRequest,
    GachaPrizeOrderRequest,
    GachaSetCopyRequest,
    GachaSetCopyResponse,
    GachaPrizeCreate,
    GachaPrizeResponse,
    GachaPrizeUpdate,
    PrizeOverrideCreate,
    PrizeOverrideResponse,
    GachaRollRequest,
    GachaRollResponse,
    DistributionBonusRequest,
    FinalizeResponse,
    GachaPityGrantChooseRequest,
    GachaPityGrantChooseResponse,
    GachaPityGrantListResponse,
    GachaPityGrantResponse,
)
from app.services.gacha_engine import (
    create_gacha_set,
    get_gacha_set_by_id,
    get_project_gacha_sets,
    update_gacha_set,
    copy_gacha_set,
    copy_gacha_set_across,
    add_gacha_prize,
    delete_gacha_prize,
    delete_gacha_set,
    update_gacha_set_status,
    roll_gacha,
    process_deferred_pity_grants,
    choose_pity_grant,
    get_target_gacha_summary,
    sync_target_distribution,
    _load_tags_for_set,
    use_distribution_bonus,
    get_set_drawn_prize_ids,
    get_target_won_prize_ids,
)
from app.services.probability_service import calculate_prize_probabilities, fixed_shares, pickup_weights, validate_gacha_set_probability
from app.services.pt import convert_pt_to_rolls, cost_for_rolls
from app.services.gacha_engine import _drawable_prizes, _load_tags_for_set, effective_bundles
from app.services.project import is_project_owner, refuse_solo, touch_project_used
from app.models.gacha import DeferredPityGrant, GachaDraw, GachaPityGrant, GachaPrize, GachaSet, GachaSetStatus, in_display_order
from app.models.target import Target
from app.models.project import Project
from app.models.prize_tag import PrizeTag
from app.utils.short_code import share_path

router = APIRouter()


def _build_prize_response(p, calculated_probability: Optional[float] = None) -> GachaPrizeResponse:
    """Build a GachaPrizeResponse from a GachaPrize model."""
    tag_dict = None
    if p.tag:
        tag_dict = {
            "id": p.tag.id,
            "name": p.tag.name,
            "color": p.tag.color,
            "probability": float(p.tag.probability) if p.tag.probability is not None else None,
        }
    file_dict = None
    if p.file:
        file_dict = {
            "id": p.file.id,
            "original_name": p.file.original_name,
            "file_size": p.file.file_size,
        }
    return GachaPrizeResponse(
        id=p.id,
        gacha_set_id=p.gacha_set_id,
        file_id=p.file_id,
        tag_id=p.tag_id,
        tag=tag_dict,
        name=p.name,
        description=p.description,
        weight=p.weight,
        is_lose=p.is_lose,
        lose_message=p.lose_message,
        created_at=p.created_at,
        file=file_dict,
        calculated_probability=calculated_probability,
        is_pending=bool(getattr(p, "is_pending", False)),
        is_pickup=bool(p.is_pickup),
        comp_eligible=p.comp_eligible is not False,
    )


def _calc_fixed_probabilities(gs, prizes_orm) -> dict:
    """Calculate per-prize probabilities for fixed probability mode (tag probability divided equally).
    ピックアップのある等級は probability_service.fixed_shares の割り方（#381）。"""
    from collections import defaultdict
    from decimal import Decimal
    prizes_by_tag = defaultdict(list)
    for p in prizes_orm:
        if p.tag_id and p.tag and p.tag.probability is not None:
            prizes_by_tag[p.tag_id].append(p)
    prob_map = {}
    for tag_prizes in prizes_by_tag.values():
        tag_prob = float(tag_prizes[0].tag.probability)
        if any(p.is_pickup for p in tag_prizes):
            for pid, share in fixed_shares(gs, tag_prizes, Decimal(str(tag_prizes[0].tag.probability))).items():
                prob_map[pid] = float(share)
            continue
        per = tag_prob / len(tag_prizes)
        for p in tag_prizes:
            prob_map[p.id] = per
    return prob_map


def _build_set_response(gs, prizes_list=None, prizes_copied: int = None) -> GachaSetResponse:
    """Build a GachaSetResponse from a GachaSet model."""
    if prizes_list is not None:
        prizes = prizes_list
    else:
        prizes_orm = in_display_order(gs.prizes or [])  # 表示の並び（#275）。抽選の並びは gs.prizes のまま
        is_fixed = gs.probability_mode and getattr(gs.probability_mode, 'value', gs.probability_mode) == 'fixed'
        if is_fixed:
            prob_map = _calc_fixed_probabilities(gs, prizes_orm)
            prizes = [_build_prize_response(p, calculated_probability=prob_map.get(p.id)) for p in prizes_orm]
        else:
            total_weight = sum(p.weight for p in prizes_orm)
            eff = pickup_weights(gs, prizes_orm)  # ピックアップが無ければ重みそのもの（#381）
            if total_weight:
                prob_map = {p.id: (float(eff[p.id]) / total_weight) * 100 for p in prizes_orm}
            else:
                prob_map = {}
            prizes = [_build_prize_response(p, calculated_probability=prob_map.get(p.id)) for p in prizes_orm]
    total_weight = sum(p.weight for p in gs.prizes) if gs.prizes else 0
    roll_count = int(getattr(gs, "_roll_count", 0) or 0)
    has_rolls = bool(getattr(gs, "_has_rolls", False))  # 取り消した引き・取り込みの開始値も数える（4b・#228）
    return GachaSetResponse(
        id=gs.id,
        project_id=gs.project_id,
        name=gs.name,
        description=gs.description,
        draw_mode=gs.draw_mode,
        probability_mode=gs.probability_mode,
        source_set_id=gs.source_set_id,
        status=gs.status,
        pity_enabled=gs.pity_enabled,
        pity_count=gs.pity_count,
        pity_counts_free=gs.pity_counts_free,
        pity_rules=gs.pity_rules,
        point_ceiling_enabled=gs.point_ceiling_enabled,
        point_ceiling_count=gs.point_ceiling_count,
        pt_per_roll=gs.pt_per_roll,
        bundle_count=gs.bundle_count,
        bundle_price=gs.bundle_price,
        bundles=effective_bundles(gs),
        show_rates=bool(getattr(gs, "show_rates", False)),
        completion_pt=gs.completion_pt,
        pickup_rate=gs.pickup_rate or 200,
        discord_new_only=bool(getattr(gs, "discord_new_only", False)),
        free_roll_count=gs.free_roll_count,
        distributed_at=gs.distributed_at,
        sort_order=gs.sort_order or 0,
        created_at=gs.created_at,
        prizes=prizes,
        total_weight=total_weight,
        roll_count=roll_count,
        duplicate_count=int(getattr(gs, "_duplicate_count", 0) or 0),
        has_rolls=has_rolls,
        can_edit=not has_rolls,
        prizes_copied=prizes_copied,
    )


# ============== Gacha Set Endpoints ==============

@router.post("/projects/{project_id}/gacha-sets", response_model=GachaSetResponse, status_code=status.HTTP_201_CREATED)
async def create_new_gacha_set(
    project_id: int,
    gacha_data: GachaSetCreate,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db)
):
    """
    Create a new gacha set (Project Owner only).
    """
    if not await is_project_owner(db, current_user.id, project_id):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="この操作にはイベントオーナー権限が必要です"
        )
    await refuse_solo(db, project_id)

    gacha_set = await create_gacha_set(
        db=db,
        project_id=project_id,
        name=gacha_data.name,
        description=gacha_data.description,
        draw_mode=gacha_data.draw_mode,
        probability_mode=gacha_data.probability_mode,
        pity_enabled=gacha_data.pity_enabled,
        pity_count=gacha_data.pity_count,
        pity_counts_free=gacha_data.pity_counts_free,
        pity_rules=gacha_data.pity_rules,
        point_ceiling_enabled=gacha_data.point_ceiling_enabled,
        point_ceiling_count=gacha_data.point_ceiling_count,
        pt_per_roll=gacha_data.pt_per_roll,
        bundle_count=gacha_data.bundle_count,
        bundle_price=gacha_data.bundle_price,
        completion_pt=gacha_data.completion_pt,
        free_roll_count=gacha_data.free_roll_count,
        bundles=gacha_data.bundles,
        tags=[t.model_dump() for t in gacha_data.tags] if gacha_data.tags is not None else None,
    )
    if gacha_data.show_rates or gacha_data.discord_new_only:
        gacha_set.show_rates = bool(gacha_data.show_rates)
        gacha_set.discord_new_only = gacha_data.discord_new_only
        await db.commit()

    return GachaSetResponse(
        id=gacha_set.id,
        project_id=gacha_set.project_id,
        name=gacha_set.name,
        description=gacha_set.description,
        draw_mode=gacha_set.draw_mode,
        probability_mode=gacha_set.probability_mode,
        source_set_id=gacha_set.source_set_id,
        status=gacha_set.status,
        pity_enabled=gacha_set.pity_enabled,
        pity_count=gacha_set.pity_count,
        pity_counts_free=gacha_set.pity_counts_free,
        pity_rules=gacha_set.pity_rules,
        point_ceiling_enabled=gacha_set.point_ceiling_enabled,
        point_ceiling_count=gacha_set.point_ceiling_count,
        pt_per_roll=gacha_set.pt_per_roll,
        bundle_count=gacha_set.bundle_count,
        bundle_price=gacha_set.bundle_price,
        bundles=effective_bundles(gacha_set),
        show_rates=bool(gacha_set.show_rates),
        completion_pt=gacha_set.completion_pt,
        pickup_rate=gacha_set.pickup_rate or 200,
        discord_new_only=bool(getattr(gacha_set, "discord_new_only", False)),
        free_roll_count=gacha_set.free_roll_count,
        distributed_at=gacha_set.distributed_at,
        sort_order=gacha_set.sort_order or 0,
        created_at=gacha_set.created_at,
        prizes=[],
        total_weight=0,
        roll_count=0,
        has_rolls=False,
        can_edit=True
    )


@router.get("/projects/{project_id}/gacha-sets", response_model=Union[GachaSetSummaryListResponse, GachaSetListResponse])
async def list_gacha_sets(
    project_id: int,
    include_distributed: bool = FastAPIQuery(False, description="終えたガチャも返す（D9）"),
    q: Optional[str] = FastAPIQuery(None),
    status_filter: str = FastAPIQuery("all", alias="status", pattern="^(all|active|draft)$"),
    sort: str = FastAPIQuery("order", pattern="^(order|last_rolled|created|name)$", description="order = 配信者が決めた並び（#356）"),
    view: str = FastAPIQuery("full", pattern="^(full|summary)$"),
    page: Optional[int] = FastAPIQuery(None, ge=1),
    page_size: int = FastAPIQuery(50, ge=1, le=100),
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db)
):
    """
    List all gacha sets for a project.
    """
    if not await is_project_owner(db, current_user.id, project_id):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="この操作にはイベントオーナー権限が必要です"
        )

    await touch_project_used(db, project_id)
    filters = [GachaSet.project_id == project_id]
    if not include_distributed:
        filters.append(GachaSet.status != GachaSetStatus.DISTRIBUTED.value)
    if status_filter != "all":
        filters.append(GachaSet.status == status_filter)
    if q and q.strip():
        filters.append(GachaSet.name.ilike(f"%{q.strip()}%"))

    status_counts_rows = (await db.execute(
        select(GachaSet.status, func.count(GachaSet.id)).where(*filters).group_by(GachaSet.status)
    )).all()
    status_counts = {row[0]: int(row[1]) for row in status_counts_rows}
    total = sum(status_counts.values())

    roll_stats = roll_store.set_stats()

    def _apply_sort(stmt):
        if sort == "order":
            return stmt.order_by(GachaSet.sort_order.asc(), GachaSet.id.asc())
        if page is None and not include_distributed and sort == "created" and q is None and status_filter == "all":
            return stmt.order_by(GachaSet.id.asc())
        if sort == "last_rolled":
            return stmt.order_by(
                roll_stats.c.last_rolled_at.desc().nulls_last(),
                GachaSet.created_at.desc(),
                GachaSet.id.desc(),
            )
        if sort == "name":
            return stmt.order_by(func.lower(GachaSet.name).asc(), GachaSet.id.asc())
        return stmt.order_by(GachaSet.created_at.desc(), GachaSet.id.desc())

    if view == "summary":
        prize_stats = (
            select(
                GachaPrize.gacha_set_id.label("gacha_set_id"),
                func.count(GachaPrize.id).label("prize_count"),
                func.coalesce(
                    func.sum(case((GachaPrize.is_lose == False, 1), else_=0)),  # noqa: E712
                    0,
                ).label("win_prize_count"),
            )
            .group_by(GachaPrize.gacha_set_id)
            .subquery()
        )
        filtered = _apply_sort(
            select(
                GachaSet.id,
                GachaSet.project_id,
                GachaSet.name,
                GachaSet.status,
                GachaSet.draw_mode,
                GachaSet.pt_per_roll,
                GachaSet.sort_order,
                GachaSet.created_at,
                func.coalesce(roll_stats.c.roll_count, 0).label("roll_count"),
                roll_stats.c.last_rolled_at,
                func.coalesce(prize_stats.c.prize_count, 0).label("prize_count"),
                func.coalesce(prize_stats.c.win_prize_count, 0).label("win_prize_count"),
            )
            .outerjoin(roll_stats, roll_stats.c.gacha_set_id == GachaSet.id)
            .outerjoin(prize_stats, prize_stats.c.gacha_set_id == GachaSet.id)
            .where(*filters)
        )
        if page is not None:
            rows = (await db.execute(filtered.offset((page - 1) * page_size).limit(page_size))).all()
        else:
            rows = (await db.execute(filtered)).all()
        summary_items = [
            GachaSetSummaryResponse(
                id=row.id,
                project_id=row.project_id,
                name=row.name,
                status=row.status,
                draw_mode=row.draw_mode,
                pt_per_roll=row.pt_per_roll,
                sort_order=row.sort_order or 0,
                created_at=row.created_at,
                roll_count=int(row.roll_count or 0),
                last_rolled_at=row.last_rolled_at,
                prize_count=int(row.prize_count or 0),
                win_prize_count=int(row.win_prize_count or 0),
            )
            for row in rows
        ]
        return GachaSetSummaryListResponse(items=summary_items, total=total, status_counts=status_counts)

    # 被り = リスナーごとの（当たり − 景品の種類）の合計。COUNT(DISTINCT (a, b)) は SQLite で通らないので 2 段で数える
    dup_lines = roll_store.lines(name="dup_lines", cols=("gacha_set_id", "target_id", "gacha_prize_id"))
    per_listener = (
        select(
            dup_lines.c.gacha_set_id,
            (roll_store.total(dup_lines) - func.count(func.distinct(dup_lines.c.gacha_prize_id))).label("dup"),
        )
        .join(GachaPrize, dup_lines.c.gacha_prize_id == GachaPrize.id)
        .where(GachaPrize.is_lose == False)  # noqa: E712
        .group_by(dup_lines.c.gacha_set_id, dup_lines.c.target_id)
        .subquery()
    )
    dup_stats = (
        select(per_listener.c.gacha_set_id, func.sum(per_listener.c.dup).label("duplicate_count"))
        .group_by(per_listener.c.gacha_set_id)
        .subquery()
    )
    filtered = _apply_sort(
        select(GachaSet, func.coalesce(roll_stats.c.roll_count, 0).label("roll_count"), roll_stats.c.last_rolled_at,
               func.coalesce(dup_stats.c.duplicate_count, 0).label("duplicate_count"))
        .outerjoin(roll_stats, roll_stats.c.gacha_set_id == GachaSet.id)
        .outerjoin(dup_stats, dup_stats.c.gacha_set_id == GachaSet.id)
        .where(*filters)
    )

    if page is not None:
        rows = (await db.execute(filtered.offset((page - 1) * page_size).limit(page_size))).all()
    else:
        rows = (await db.execute(filtered)).all()
    sets = [row[0] for row in rows]
    stats = {row[0].id: (int(row[1] or 0), row[2], int(row[3] or 0)) for row in rows}
    drawn = await roll_store.sets_with_rolls(db, [gacha_set.id for gacha_set in sets])
    for gacha_set in sets:
        gacha_set._roll_count, gacha_set._last_rolled_at, gacha_set._duplicate_count = stats[gacha_set.id]
        gacha_set._has_rolls = gacha_set.id in drawn

    items = []
    for gacha_set in sets:
        response = _build_set_response(gacha_set)
        response.last_rolled_at = getattr(gacha_set, "_last_rolled_at", None)
        items.append(response)

    return GachaSetListResponse(items=items, total=total, status_counts=status_counts)


@router.post("/projects/{project_id}/gacha-sets/bulk")
async def bulk_gacha_sets(
    project_id: int,
    data: GachaSetBulkRequest,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    if not await is_project_owner(db, current_user.id, project_id):
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="この操作にはイベントオーナー権限が必要です")

    sets = (await db.scalars(
        select(GachaSet).where(GachaSet.project_id == project_id, GachaSet.id.in_(data.ids))
    )).all()
    sets_by_id = {gacha_set.id: gacha_set for gacha_set in sets}
    ids = list(sets_by_id)
    if data.action == "move":
        # 取り消した引きも数える（#416: 取り消した記録は移す前のイベントのメンバーを指したまま残るため）
        locked = await roll_store.sets_with_rolls(db, ids)
    elif data.action == "delete":
        # 削除は記録ごと消えるので、取り消しを除いた連数と取り込みの開始値で判定する
        roll_counts = await roll_store.set_roll_counts(db, ids)
        locked = {set_id for set_id in ids if roll_counts.get(set_id, 0) > 0} | await roll_store.tallied_sets(db, ids)
    else:
        locked = set()
    skipped = [set_id for set_id in data.ids if set_id not in sets_by_id or set_id in locked]
    processed = [set_id for set_id in data.ids if set_id in sets_by_id and set_id not in skipped]

    if data.action == "activate":
        for set_id in processed:
            sets_by_id[set_id].status = GachaSetStatus.ACTIVE.value
    elif data.action == "deactivate":
        for set_id in processed:
            sets_by_id[set_id].status = GachaSetStatus.DRAFT.value
    elif data.action == "move":
        if data.to_project_id is None:
            raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail="移動先のイベントが必要です")
        # 単体のガチャを外へ出すのは取り込みの move だけ（メンバー・受け取り・直した記録も一緒に移すため）
        await refuse_solo(db, project_id)
        to_project = await db.get(Project, data.to_project_id)
        # 単体のガチャの隠れたイベント（#346 案 A、ガチャ 1 個だけ）へは移さない
        if to_project is None or to_project.created_by != current_user.id or to_project.is_solo:
            raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="この操作にはイベントオーナー権限が必要です")
        # 移した先では最後に並べる（#356）
        top = await db.scalar(select(func.max(GachaSet.sort_order)).where(GachaSet.project_id == data.to_project_id))
        for i, set_id in enumerate(processed):
            sets_by_id[set_id].project_id = data.to_project_id
            sets_by_id[set_id].sort_order = (-1 if top is None else top) + 1 + i
        # メンバーごとのファイル（#383）は移す前のイベントのメンバーの物なので外す（メンバーは移らない）
        from sqlalchemy import delete as _delete
        from app.models.gacha import PrizeFileOverride
        await db.execute(_delete(PrizeFileOverride).where(PrizeFileOverride.gacha_prize_id.in_(
            select(GachaPrize.id).where(GachaPrize.gacha_set_id.in_(processed)))))

    if data.action == "delete":
        for set_id in processed:
            await delete_gacha_set(db, set_id, project_id)
    elif processed:
        await db.commit()

    return {"processed": processed, "skipped": skipped}


# 並びと取り込み（#356）。/gacha-sets/{gacha_set_id} より前に置く（後ろだと {gacha_set_id} に当たって 422 になる）

@router.put("/projects/{project_id}/gacha-sets/order")
async def reorder_gacha_sets(
    project_id: int,
    data: GachaSetOrderRequest,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    await gacha_import.owned_event(db, current_user.id, project_id)
    return {"ids": await gacha_import.reorder(db, project_id, data.ids)}


@router.get("/projects/{project_id}/gacha-sets/import-sources")
async def gacha_import_sources(
    project_id: int,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    dest = await gacha_import.owned_event(db, current_user.id, project_id)
    return {"items": await gacha_import.import_sources(db, current_user.id, dest)}


@router.get("/projects/{project_id}/gacha-sets/copy-sources", response_model=GachaSetCopySourceListResponse)
async def gacha_copy_sources(
    project_id: int,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    dest = await gacha_import.owned_event(db, current_user.id, project_id)
    return {"items": await gacha_import.copy_sources(db, current_user.id, dest)}


@router.post("/projects/{project_id}/gacha-sets/import")
async def import_gacha_sets(
    project_id: int,
    data: GachaSetImportRequest,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    sets, added = await gacha_import.import_sets(db, current_user.id, project_id, data.items)
    return {"items": [_build_set_response(s) for s in sets], "added_tag_names": added}


@router.patch("/projects/{project_id}/gacha-sets/{gacha_set_id}/prizes/bulk")
async def bulk_gacha_prizes(
    project_id: int,
    gacha_set_id: int,
    data: GachaPrizeBulkRequest,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    if not await is_project_owner(db, current_user.id, project_id):
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="この操作にはイベントオーナー権限が必要です")
    await _set_in_project(db, project_id, gacha_set_id)

    prizes = (await db.scalars(
        select(GachaPrize).where(GachaPrize.gacha_set_id == gacha_set_id, GachaPrize.id.in_(data.ids))
    )).all()
    prizes_by_id = {prize.id: prize for prize in prizes}
    skipped: list[int] = []
    processed: list[int] = []
    if await roll_store.set_has_rolls(db, gacha_set_id):
        # 抽選済みのガチャは重み・等級・削除のどれも変えない（取り消した引き・開始値も数える、4b・#228）
        return {"processed": processed, "skipped": list(data.ids)}
    if data.delete:
        for prize_id in data.ids:
            if prize_id not in prizes_by_id:
                skipped.append(prize_id)
            else:
                await db.delete(prizes_by_id[prize_id])
                processed.append(prize_id)
        await db.flush()
        hit_prizes_left = await db.scalar(select(func.count(GachaPrize.id)).where(
            GachaPrize.gacha_set_id == gacha_set_id, GachaPrize.is_lose == False  # noqa: E712
        ))
        if not hit_prizes_left:
            gacha_set = await db.get(GachaSet, gacha_set_id)
            gacha_set.status = GachaSetStatus.DRAFT.value
    else:
        for prize_id in data.ids:
            prize = prizes_by_id.get(prize_id)
            if prize is None:
                skipped.append(prize_id)
                continue
            if data.rate is not None:
                prize.weight = data.rate
            if data.tag_id is not None:
                from app.services.prize_tag import tag_for_set
                prize.tag_id = await tag_for_set(db, project_id, gacha_set_id, data.tag_id)
            processed.append(prize_id)

    await db.commit()
    return {"processed": processed, "skipped": skipped}


@router.put("/projects/{project_id}/gacha-sets/{gacha_set_id}/prizes/order", response_model=GachaSetResponse)
async def reorder_gacha_prizes(
    project_id: int,
    gacha_set_id: int,
    data: GachaPrizeOrderRequest,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """景品の表示順（#275）。確率に効かないので抽選済みでも通る。抽選の並び（重みの大きい順）は変えない。"""
    if not await is_project_owner(db, current_user.id, project_id):
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="この操作にはイベントオーナー権限が必要です")
    await _set_in_project(db, project_id, gacha_set_id)
    found = dict((await db.execute(select(GachaPrize.id, GachaPrize.gacha_set_id).where(GachaPrize.id.in_(data.ids)))).all())
    if any(found.get(i) != gacha_set_id for i in data.ids):
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="景品が見つかりません")
    mine = set((await db.scalars(select(GachaPrize.id).where(GachaPrize.gacha_set_id == gacha_set_id))).all())
    if len(data.ids) != len(set(data.ids)) or set(data.ids) != mine:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail="このガチャの景品をすべて 1 回ずつ並べてください")
    if data.ids:
        await db.execute(update(GachaPrize).where(GachaPrize.gacha_set_id == gacha_set_id, GachaPrize.id.in_(data.ids))
                         .values(sort_order=case({pid: i for i, pid in enumerate(data.ids)}, value=GachaPrize.id)))
    await db.commit()
    return _build_set_response(await get_gacha_set_by_id(db, gacha_set_id, project_id))


@router.get("/projects/{project_id}/gacha-sets/{gacha_set_id}", response_model=GachaSetResponse)
async def get_gacha_set_detail(
    project_id: int,
    gacha_set_id: int,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db)
):
    """
    Get a specific gacha set.
    """
    if not await is_project_owner(db, current_user.id, project_id):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="この操作にはイベントオーナー権限が必要です"
        )

    gacha_set = await get_gacha_set_by_id(db, gacha_set_id, project_id)

    if not gacha_set:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="ガチャセットが見つかりません"
        )

    return _build_set_response(gacha_set)


@router.patch("/projects/{project_id}/gacha-sets/{gacha_set_id}", response_model=GachaSetResponse)
async def update_gacha_set_detail(
    project_id: int,
    gacha_set_id: int,
    gacha_data: GachaSetUpdate,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db)
):
    """
    Update a gacha set (only if no rolls exist).
    """
    if not await is_project_owner(db, current_user.id, project_id):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="この操作にはイベントオーナー権限が必要です"
        )

    # 見せ方だけの項目（排出率の表示・名前・説明・Discord に送る範囲）は抽選に関係しないので、回した後でも変えられる（D11・#385）
    LOOKS = {"show_rates", "name", "description", "discord_new_only"}
    fields = gacha_data.model_fields_set - LOOKS
    if gacha_data.model_fields_set & LOOKS:
        gs = await get_gacha_set_by_id(db, gacha_set_id, project_id)
        if not gs:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="ガチャセットが見つかりません")
        if "show_rates" in gacha_data.model_fields_set:
            gs.show_rates = bool(gacha_data.show_rates)
        if "name" in gacha_data.model_fields_set and gacha_data.name:
            gs.name = gacha_data.name
        if "description" in gacha_data.model_fields_set:
            gs.description = gacha_data.description
        if gacha_data.discord_new_only is not None:
            gs.discord_new_only = gacha_data.discord_new_only
        await db.commit()
        if not fields:
            await db.refresh(gs, attribute_names=["prizes", "rolls"])
            return _build_set_response(gs)

    gacha_set = await update_gacha_set(
        db=db,
        gacha_set_id=gacha_set_id,
        project_id=project_id,
        name=gacha_data.name,
        description=gacha_data.description,
        draw_mode=gacha_data.draw_mode,
        probability_mode=gacha_data.probability_mode,
        pity_enabled=gacha_data.pity_enabled,
        pity_count=gacha_data.pity_count,
        pity_counts_free=gacha_data.pity_counts_free,
        pity_rules=gacha_data.pity_rules,
        point_ceiling_enabled=gacha_data.point_ceiling_enabled,
        point_ceiling_count=gacha_data.point_ceiling_count,
        pt_per_roll=gacha_data.pt_per_roll,
        bundle_count=gacha_data.bundle_count,
        bundle_price=gacha_data.bundle_price,
        completion_pt=gacha_data.completion_pt,
        free_roll_count=gacha_data.free_roll_count,
        bundles=gacha_data.bundles,
        pickup_rate=gacha_data.pickup_rate,
        explicit=gacha_data.model_fields_set,
    )

    return _build_set_response(gacha_set)


@router.post("/projects/{project_id}/gacha-sets/{gacha_set_id}/copy", response_model=GachaSetResponse, status_code=status.HTTP_201_CREATED)
async def copy_gacha_set_endpoint(
    project_id: int,
    gacha_set_id: int,
    copy_data: GachaSetCopyRequest,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db)
):
    """
    Copy a gacha set with all its prizes.
    """
    if not await is_project_owner(db, current_user.id, project_id):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="この操作にはイベントオーナー権限が必要です"
        )
    await refuse_solo(db, project_id)

    new_name = (copy_data.name or "").strip() or None
    draw_mode = copy_data.draw_mode
    if draw_mode is not None and draw_mode not in ("exhaustible_set", "exhaustible_target", "exhaustible", "repeatable"):
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail="引き方が正しくありません")

    # 作るシート: 別のイベント（同じ配信者）のガチャからも作れる
    src_pid = await db.scalar(select(GachaSet.project_id).where(GachaSet.id == gacha_set_id))
    if src_pid is not None and src_pid != project_id:
        new_set = await copy_gacha_set_across(db=db, source_set_id=gacha_set_id, target_project_id=project_id,
                                              user_id=current_user.id, new_name=new_name, draw_mode=draw_mode)
        return _build_set_response(new_set, prizes_copied=len(new_set.prizes) if new_set.prizes else 0)

    new_set = await copy_gacha_set(
        db=db,
        source_set_id=gacha_set_id,
        new_name=new_name,
        draw_mode=draw_mode,
        project_id=project_id,
    )

    return _build_set_response(new_set, prizes_copied=len(new_set.prizes) if new_set.prizes else 0)


async def _set_in_project(db: AsyncSession, project_id: int, gacha_set_id: int) -> None:
    """ガチャがこのイベントの物か確かめる（他のイベントのガチャを操作させない）。"""
    pid = await db.scalar(select(GachaSet.project_id).where(GachaSet.id == gacha_set_id))
    if pid != project_id:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="ガチャセットが見つかりません")


@router.post("/projects/{project_id}/gacha-sets/{gacha_set_id}/activate")
async def activate_gacha_set(
    project_id: int,
    gacha_set_id: int,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db)
):
    """
    Activate a gacha set for rolling.
    """
    if not await is_project_owner(db, current_user.id, project_id):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="この操作にはイベントオーナー権限が必要です"
        )

    await _set_in_project(db, project_id, gacha_set_id)
    gacha_set = await update_gacha_set_status(
        db=db,
        gacha_set_id=gacha_set_id,
        new_status=GachaSetStatus.ACTIVE.value
    )

    return {"message": "ガチャセットを有効化しました", "status": gacha_set.status}


@router.post("/projects/{project_id}/gacha-sets/{gacha_set_id}/archive")
async def archive_gacha_set(
    project_id: int,
    gacha_set_id: int,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db)
):
    """
    Archive (terminate) an active gacha set.
    """
    if not await is_project_owner(db, current_user.id, project_id):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="この操作にはイベントオーナー権限が必要です"
        )

    await _set_in_project(db, project_id, gacha_set_id)
    # 下書きを終えると公開のページに出て、元に戻すと有効になるので、下書きは終えられない（#495）
    if await db.scalar(select(GachaSet.status).where(GachaSet.id == gacha_set_id)) == GachaSetStatus.DRAFT.value:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="下書きのガチャは終えられません。使わない時は削除してください"
        )
    gacha_set = await update_gacha_set_status(
        db=db,
        gacha_set_id=gacha_set_id,
        new_status=GachaSetStatus.DISTRIBUTED.value
    )

    return {"message": "ガチャセットを終了しました", "status": gacha_set.status}


@router.post("/projects/{project_id}/gacha-sets/{gacha_set_id}/to-weight")
async def fixed_to_weight(
    project_id: int,
    gacha_set_id: int,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db)
):
    """固定確率のガチャを、今と同じ確率になる重みへ写して重み方式にする（D10・#133）。

    固定確率はレアリティの確率（イベント全体で共有）で決まるので、1 つのガチャの % を直すと
    他のガチャにも響く。直す前にこのガチャだけ重みへ写せば、写した直後は確率が変わらず、
    その後の直しは他のガチャに響かない。重み方式のガチャはそのまま返す。
    """
    if not await is_project_owner(db, current_user.id, project_id):
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="この操作にはイベントオーナー権限が必要です")
    await _set_in_project(db, project_id, gacha_set_id)
    gs = await get_gacha_set_by_id(db, gacha_set_id, project_id)
    if not gs:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="ガチャセットが見つかりません")
    if not gs.is_fixed_probability:
        return _build_set_response(gs)
    if gs._has_rolls:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST,
                            detail="既にガチャ実行履歴があるため編集できません。複製して新しいセットを作成してください。")
    prizes = list(gs.prizes)
    tag_ids = {p.tag_id for p in prizes if p.tag_id is not None}
    tags = {t.id: t for t in (await db.execute(select(PrizeTag).where(PrizeTag.id.in_(tag_ids)))).scalars().all()} if tag_ids else {}
    probs = calculate_prize_probabilities(gs, prizes, tags, pickup=False)  # ピックアップは重みに写した後も掛かる（#381）
    if not probs or sum(probs.values()) <= 0:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="今の確率が決まっていないので、重みに写せません")
    for p in prizes:
        # 1 万分率の整数（0.01% 刻み）。確率 0 の景品は重み 0（出ない）のまま
        p.weight = int(round(float(probs.get(p.id, 0)) * 10000))
    gs.probability_mode = "weight"
    await db.commit()
    gs = await get_gacha_set_by_id(db, gacha_set_id, project_id)
    return _build_set_response(gs)


@router.post("/projects/{project_id}/finish")
async def finish_project_sets(
    project_id: int,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db)
):
    """企画を終える（D9）: まだ終えていないガチャを全部終える。回せなくなるだけで、受け取りリンクと記録はそのまま。"""
    if not await is_project_owner(db, current_user.id, project_id):
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="この操作にはイベントオーナー権限が必要です")
    # 終えるのは有効なガチャだけ。下書きは下書きのまま残す（公開のページに出さず、元に戻しても有効にしない, #495）
    sets = list((await db.execute(select(GachaSet).where(
        GachaSet.project_id == project_id, GachaSet.status == GachaSetStatus.ACTIVE.value))).scalars().all())
    now = datetime.now(timezone.utc)
    for gs in sets:
        gs.status = GachaSetStatus.DISTRIBUTED.value
        gs.distributed_at = now
    await db.commit()
    return {"finished": len(sets), "gacha_set_ids": [gs.id for gs in sets]}


@router.get("/projects/{project_id}/gacha-archive-history")
async def get_gacha_history(
    project_id: int,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db)
):
    """
    Get history of gacha sets (including non-archived) for a project.
    """
    if not await is_project_owner(db, current_user.id, project_id):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="この操作にはイベントオーナー権限が必要です"
        )

    all_sets = await get_project_gacha_sets(db, project_id)
    history_sets = [gs for gs in all_sets if gs._roll_count > 0]
    from app.services import roll_store
    all_rolls = await roll_store.hydrate(db, await roll_store.rolls_for(db, gacha_set_ids=[gs.id for gs in history_sets], order="id"), target=True)
    by_set: dict = {}
    for r in all_rolls:
        by_set.setdefault(r.gacha_set_id, []).append(r)

    items = []
    for gs in history_sets:
        roll_count = gs._roll_count
        # Build rolls detail
        rolls_detail = []
        for r in by_set.get(gs.id, []):
            tag_dict = None
            if r.prize and r.prize.tag:
                tag_dict = {"id": r.prize.tag.id, "name": r.prize.tag.name, "color": r.prize.tag.color}
            rolls_detail.append({
                "id": r.id,
                "target_name": r.target.name if r.target else "(削除済み)",
                "prize_name": r.prize.name if r.prize else "(削除済み)",
                "is_lose": r.prize.is_lose if r.prize else False,
                "is_pity": r.is_pity,
                "tag": tag_dict,
                "rolled_at": r.rolled_at.isoformat() if r.rolled_at else None,
            })
        items.append({
            "id": gs.id,
            "name": gs.name,
            "description": gs.description,
            "draw_mode": gs.draw_mode,
            "status": gs.status,
            "created_at": gs.created_at.isoformat() if gs.created_at else None,
            "distributed_at": gs.distributed_at.isoformat() if gs.distributed_at else None,
            "roll_count": roll_count,
            "rolls": rolls_detail,
        })

    return {"items": items, "total": len(items)}


@router.delete("/projects/{project_id}/gacha-sets/{gacha_set_id}", status_code=status.HTTP_204_NO_CONTENT)
async def remove_gacha_set(
    project_id: int,
    gacha_set_id: int,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db)
):
    """
    Delete a gacha set and its related history.
    """
    if not await is_project_owner(db, current_user.id, project_id):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="この操作にはイベントオーナー権限が必要です"
        )

    await delete_gacha_set(db, gacha_set_id, project_id)


# ============== Gacha Prize Endpoints ==============

@router.post("/projects/{project_id}/gacha-sets/{gacha_set_id}/prizes", response_model=GachaPrizeResponse, status_code=status.HTTP_201_CREATED)
async def add_prize(
    project_id: int,
    gacha_set_id: int,
    prize_data: GachaPrizeCreate,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db)
):
    """
    Add a prize to a gacha set (Project Owner only).
    """
    if not await is_project_owner(db, current_user.id, project_id):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="この操作にはイベントオーナー権限が必要です"
        )

    from app.services.prize_tag import tag_for_set
    await _set_in_project(db, project_id, gacha_set_id)
    tag_id = await tag_for_set(db, project_id, gacha_set_id, prize_data.tag_id)
    # ファイル無しの当たり景品は「仮置き」として作る（受け取りページでは名前と「準備中」。後からファイルを設定する）
    prize = await add_gacha_prize(
        db=db,
        gacha_set_id=gacha_set_id,
        name=prize_data.name,
        weight=prize_data.weight,
        file_id=prize_data.file_id,
        description=prize_data.description,
        is_lose=prize_data.is_lose,
        lose_message=prize_data.lose_message,
        tag_id=tag_id,
        point_value=prize_data.point_value,
    )

    return _build_prize_response(prize)


@router.delete("/projects/{project_id}/gacha-sets/{gacha_set_id}/prizes/{prize_id}")
async def remove_prize(
    project_id: int,
    gacha_set_id: int,
    prize_id: int,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db)
):
    """
    Remove a prize from a gacha set (only if no rolls exist).
    """
    if not await is_project_owner(db, current_user.id, project_id):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="この操作にはイベントオーナー権限が必要です"
        )

    await _set_in_project(db, project_id, gacha_set_id)
    await delete_gacha_prize(db, gacha_set_id, prize_id)

    return {"message": "景品を削除しました"}


@router.patch("/projects/{project_id}/gacha-sets/{gacha_set_id}/prizes/{prize_id}", response_model=GachaPrizeResponse)
async def update_prize(
    project_id: int,
    gacha_set_id: int,
    prize_id: int,
    prize_data: GachaPrizeUpdate,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db)
):
    """
    Update a prize in a gacha set (only if no rolls exist).
    """
    if not await is_project_owner(db, current_user.id, project_id):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="この操作にはイベントオーナー権限が必要です"
        )

    from app.models.gacha import GachaPrize
    from sqlalchemy import select

    # Verify the prize belongs to this gacha set
    gacha_set = await get_gacha_set_by_id(db, gacha_set_id, project_id)
    if not gacha_set:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="ガチャセットが見つかりません")
    prize = await db.get(GachaPrize, prize_id)
    if not prize or prize.gacha_set_id != gacha_set_id:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="景品が見つかりません")

    sent = {k for k in prize_data.model_fields_set if getattr(prize_data, k) is not None or k in ("file_id", "tag_id")}
    if gacha_set._has_rolls:
        # 引いた後も、確率に効かない欄（名前・説明・ハズレの文言・コンプの対象 #382・当たりのファイル）は直せる（#275）。
        # 前に引いた人の受け取りページ・履歴にも新しい名前・ファイルで出る。ファイルの解除と確率に効く欄は断る
        file_off = "file_id" in sent and prize_data.file_id != prize.file_id and (prize.is_lose or prize_data.file_id is None)
        if sent - {"name", "description", "lose_message", "comp_eligible", "file_id"} or file_off:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="既にガチャ実行履歴があるため景品を編集できません"
            )

    if prize_data.name is not None:
        prize.name = prize_data.name
    if prize_data.description is not None:
        prize.description = prize_data.description
    if prize_data.weight is not None:
        prize.weight = prize_data.weight
    if prize_data.is_lose is not None:
        prize.is_lose = prize_data.is_lose
    if prize_data.lose_message is not None:
        prize.lose_message = prize_data.lose_message
    if prize_data.point_value is not None:
        prize.point_value = prize_data.point_value
    if prize_data.is_pickup is True and prize.is_lose:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="ハズレはピックアップにできません")
    if prize_data.is_pickup is not None:
        prize.is_pickup = prize_data.is_pickup
    if prize_data.comp_eligible is not None:
        prize.comp_eligible = prize_data.comp_eligible
    if prize.is_lose:
        prize.is_pickup = False
    if prize_data.file_id is not None:
        from app.models.file import File as _File
        f = await db.get(_File, prize_data.file_id)
        owner = await db.scalar(select(Project.created_by).where(Project.id == project_id))
        if f is None or f.owner_id != owner:
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="ファイルが見つかりません")
        changed_after_rolls = gacha_set._has_rolls and prize.file_id != f.id
        if changed_after_rolls and prize.file_id is not None:
            # 在庫は 1 個ずつファイルで数えるので、在庫を持つファイルが絡む差し替えは記録と食い違う
            old = await db.get(_File, prize.file_id)
            if f.stock_quantity is not None or (old is not None and old.stock_quantity is not None):
                raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST,
                                    detail="既にガチャ実行履歴があるため、在庫を設定したファイルは差し替えられません。複製して調整してください")
        prize.file_id = prize_data.file_id
        if changed_after_rolls:
            # 先に引いた人の配布（Distribution.file_ids）も作り直す。受け取りページは記録から作るので、同じリンクで出る
            from app.services import roll_store as _rs
            from app.services.draw_edit import _resync_distribution
            L = _rs.lines(cols=("target_id", "gacha_prize_id"))
            winners = sorted(set((await db.execute(
                select(L.c.target_id).where(L.c.gacha_prize_id == prize.id))).scalars().all()))
            await db.flush()
            for tid in winners:
                await _resync_distribution(db, project_id, tid)
    elif 'file_id' in prize_data.model_fields_set and not prize.is_lose:
        # ファイルを外すと仮置きに戻る
        prize.file_id = None
        prize.is_placeholder = True
    if prize_data.tag_id is not None:
        from app.services.prize_tag import tag_for_set
        prize.tag_id = await tag_for_set(db, project_id, prize.gacha_set_id, prize_data.tag_id)
    elif 'tag_id' in prize_data.model_fields_set:
        prize.tag_id = None

    if prize.is_lose:
        prize.file_id = None
        prize.is_placeholder = False
    elif prize.file_id is None and 'is_lose' in sent:
        # ハズレから当たりに変えてファイルが無いときは仮置き
        prize.is_placeholder = True

    await db.commit()
    await db.refresh(prize)
    return _build_prize_response(prize)


# ---- メンバーごとのファイル（#383）。確率に効かないので抽選済みのガチャでも追加・削除できる

async def _own_prize(db: AsyncSession, user: User, project_id: int, gacha_set_id: int, prize_id: int) -> GachaPrize:
    if not await is_project_owner(db, user.id, project_id):
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="この操作にはイベントオーナー権限が必要です")
    await _set_in_project(db, project_id, gacha_set_id)
    prize = await db.get(GachaPrize, prize_id)
    if not prize or prize.gacha_set_id != gacha_set_id:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="景品が見つかりません")
    return prize


@router.get("/projects/{project_id}/gacha-sets/{gacha_set_id}/prizes/{prize_id}/overrides", response_model=List[PrizeOverrideResponse])
async def list_prize_overrides(
    project_id: int,
    gacha_set_id: int,
    prize_id: int,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db)
):
    from app.services import prize_override
    prize = await _own_prize(db, current_user, project_id, gacha_set_id, prize_id)
    return await prize_override.list_for_prize(db, prize.id)


@router.post("/projects/{project_id}/gacha-sets/{gacha_set_id}/prizes/{prize_id}/overrides", response_model=PrizeOverrideResponse)
async def set_prize_override(
    project_id: int,
    gacha_set_id: int,
    prize_id: int,
    data: PrizeOverrideCreate,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db)
):
    """この人はこの景品でこのファイル（テキストも可）を受け取る。同じ人に既にあれば置き換える。"""
    from app.models.file import File as _File
    from app.services import prize_override
    prize = await _own_prize(db, current_user, project_id, gacha_set_id, prize_id)
    if prize.is_lose:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="ハズレには設定できません")
    target = await db.get(Target, data.target_id)
    if not target or target.project_id != project_id:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="メンバーが見つかりません")
    f = await db.get(_File, data.file_id)
    owner = await db.scalar(select(Project.created_by).where(Project.id == project_id))
    if f is None or f.owner_id != owner:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="ファイルが見つかりません")
    return await prize_override.set_file(db, prize.id, target, f)


@router.delete("/projects/{project_id}/gacha-sets/{gacha_set_id}/prizes/{prize_id}/overrides/{override_id}",
               status_code=status.HTTP_204_NO_CONTENT)
async def remove_prize_override(
    project_id: int,
    gacha_set_id: int,
    prize_id: int,
    override_id: int,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db)
):
    """割当を外す。その人は景品のファイルに戻る。"""
    from app.models.gacha import PrizeFileOverride
    prize = await _own_prize(db, current_user, project_id, gacha_set_id, prize_id)
    o = await db.get(PrizeFileOverride, override_id)
    if not o or o.gacha_prize_id != prize.id:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="割当が見つかりません")
    await db.delete(o)
    await db.commit()


@router.get("/projects/{project_id}/gacha-sets/{gacha_set_id}/validate-probability")
async def validate_probability_config(
    project_id: int,
    gacha_set_id: int,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db)
):
    """
    Validate the probability configuration of a gacha set.
    Returns validation result with errors, warnings, and calculated probabilities per prize.
    """
    if not await is_project_owner(db, current_user.id, project_id):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="この操作にはイベントオーナー権限が必要です"
        )

    gacha_set = await get_gacha_set_by_id(db, gacha_set_id, project_id)
    if not gacha_set:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="ガチャセットが見つかりません")

    tags_dict = await _load_tags_for_set(db, gacha_set)
    validation = validate_gacha_set_probability(gacha_set, list(gacha_set.prizes), tags_dict)
    return validation.to_dict()


# ============== Gacha Roll Endpoints ==============


@router.post(
    "/projects/{project_id}/gacha-sets/{gacha_set_id}/pity-grants/process"
)
async def process_pending_deferred_pity_grants(
    project_id: int,
    gacha_set_id: int,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db)
):
    if not await is_project_owner(db, current_user.id, project_id):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="この操作にはイベントオーナー権限が必要です"
        )

    gacha_set = await get_gacha_set_by_id(db, gacha_set_id, project_id)
    if not gacha_set:
        raise HTTPException(status_code=404, detail="ガチャセットが見つかりません")

    target_result = await db.execute(
        select(DeferredPityGrant.target_id)
        .where(
            DeferredPityGrant.gacha_set_id == gacha_set_id,
            DeferredPityGrant.status == "pending",
        )
        .distinct()
    )
    target_ids = [row[0] for row in target_result.fetchall()]
    granted_count = 0
    pending_count = 0

    for target_id in target_ids:
        result = await process_deferred_pity_grants(
            db=db,
            gacha_set_id=gacha_set_id,
            target_id=target_id,
        )
        granted_count += result["granted_count"]
        pending_count += result["pending_count"]
        if result["granted_file_ids"]:
            await sync_target_distribution(
                db=db,
                target_id=target_id,
                project_id=project_id,
                file_ids=result["granted_file_ids"],
                gacha_set_id=gacha_set_id,
            )

    return {"granted_count": granted_count, "pending_count": pending_count}

async def _get_roll_target(
    db: AsyncSession,
    project_id: int,
    gacha_set_id: int,
    target_id: int,
) -> Optional[Target]:
    """ガチャセットと対象者が要求元イベントの物であることを確かめる。"""
    gacha_set_project_id = await db.scalar(
        select(GachaSet.project_id).where(GachaSet.id == gacha_set_id)
    )
    target = await db.get(Target, target_id)
    if (
        gacha_set_project_id != project_id
        or (target is not None and target.project_id != project_id)
    ):
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="ガチャセットまたは対象者が見つかりません",
        )
    return target


async def _resolve_roll_quantity(db: AsyncSession, gacha_set_id: int, roll_data: GachaRollRequest) -> dict:
    """pt で回すとき、pt_per_roll があれば連数に換算する（無ければ従来の 1pt=1 連）。"""
    if roll_data.pt is None:
        if roll_data.comp or not roll_data.count:
            return {"count": roll_data.count or 0, "pt_spent": 0, "pt_on_first_roll": False,
                    "pt_leftover": None, "draw_kind": "comp" if roll_data.comp else "count"}
        # 連数で回す: 記録する pt は 1 回の値段×連数（まとめ買いがあれば一番安い組み合わせ）、値段が無ければ 0
        gs = await db.get(GachaSet, gacha_set_id)
        spent = cost_for_rolls(roll_data.count, gs.pt_per_roll if gs else None, effective_bundles(gs) if gs else [])
        return {"count": roll_data.count, "pt_spent": spent, "pt_on_first_roll": spent > 0,
                "pt_leftover": None, "draw_kind": "count"}
    gacha_set = await db.get(GachaSet, gacha_set_id)
    if gacha_set is None or not gacha_set.pt_per_roll:
        return {"count": roll_data.pt, "pt_spent": roll_data.pt, "pt_on_first_roll": False,
                "pt_leftover": None, "draw_kind": "pt", "legacy": True}
    bundles = [{"bundle_count": b["rolls"], "bundle_price": b["pt"]} for b in effective_bundles(gacha_set)]
    try:
        rolls, spent, leftover = convert_pt_to_rolls(roll_data.pt, gacha_set.pt_per_roll, bundles)
    except ValueError:
        raise HTTPException(
            status_code=422,
            detail=f"pt が 1 回分に足りません（1 連 {gacha_set.pt_per_roll} pt）",
        )
    return {"count": rolls, "pt_spent": spent, "pt_on_first_roll": True,
            "pt_leftover": leftover, "draw_kind": "pt"}


def summarize_roll_results(results: list) -> list:
    """1 連 1 個の結果を景品ごとにまとめる（最初に出た順）。"""
    out: dict = {}
    for r in results:
        key = r.get("prize_id")
        it = out.get(key)
        if it is None:
            it = out[key] = {
                "prize_id": key, "prize_name": r.get("prize_name") or "", "is_lose": bool(r.get("is_lose")),
                "lose_message": r.get("lose_message"), "file_id": r.get("file_id"), "tag": r.get("tag"),
                "count": 0, "is_new": False, "pity_count": 0, "pity_rule_indexes": [],
            }
        it["count"] += 1
        if r.get("is_new"):
            it["is_new"] = True
        if r.get("is_pity"):
            it["pity_count"] += 1
            idx = r.get("pity_rule_index")
            if idx is not None and idx not in it["pity_rule_indexes"]:
                it["pity_rule_indexes"].append(idx)
    return list(out.values())


def _roll_out(result: dict, detail: Optional[str]) -> JSONResponse:
    """応答は景品ごとのまとめ。1 連 1 個の一覧は detail=rolls の時だけ付ける（1 万連で 3MB を返さない）。"""
    result = dict(result)
    result["items"] = summarize_roll_results(result.get("results") or [])
    if detail != "rolls":
        result["results"] = None
        body = GachaRollResponse(**result).model_dump(mode="json", exclude={"results"})
    else:
        body = GachaRollResponse(**result).model_dump(mode="json")
    return JSONResponse(content=body)


@router.post("/projects/{project_id}/gacha-sets/{gacha_set_id}/roll", response_model=GachaRollResponse)
async def roll_gacha_for_target(
    project_id: int,
    gacha_set_id: int,
    roll_data: GachaRollRequest,
    background: BackgroundTasks,
    detail: Optional[str] = FastAPIQuery(None, description="rolls なら 1 連 1 個の一覧も返す"),
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db)
):
    """
    Roll gacha for a target (Project Owner only).
    """
    if not await is_project_owner(db, current_user.id, project_id):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="この操作にはイベントオーナー権限が必要です"
        )

    target = await _get_roll_target(db, project_id, gacha_set_id, roll_data.target_id)

    q = await _resolve_roll_quantity(db, gacha_set_id, roll_data)
    result = await roll_gacha(
        db=db,
        gacha_set_id=gacha_set_id,
        target_id=roll_data.target_id,
        count=q["count"],
        is_free_draw=roll_data.is_free_draw,
        haipos=roll_data.haipos,
        pt_spent=q["pt_spent"],
        create_draw=not q.get("legacy"),
        comp=roll_data.comp,
        pt_on_first_roll=q["pt_on_first_roll"],
        draw_kind=q["draw_kind"],
        pt_leftover=q["pt_leftover"],
    )

    # Sync distribution if there are won files
    if result["summary"]["file_ids"]:
        await sync_target_distribution(
            db=db,
            target_id=roll_data.target_id,
            project_id=project_id,
            file_ids=result["summary"]["file_ids"],
            gacha_set_id=gacha_set_id
        )

    result["dl_url"] = f"/dl/{target.dl_token}" if not target.is_archived else None
    result["share_url"] = share_path(target.short_code) if not target.is_archived else None
    # 残高から消費（A-3）: 値段で出た pt だけ。値段の無いガチャ（legacy）・引きの無い物は消費しない
    if roll_data.use_balance and target.listener_id and result.get("draw_id") and int(result.get("pt_spent") or 0) > 0 and not q.get("legacy"):
        from app.services import pt_balance
        draw = await db.get(GachaDraw, result["draw_id"])
        memo = f"{result['gacha_set_name']} {result['total_rolls']}連"[:200]
        e, short = await pt_balance.consume(db, target.listener_id, current_user.id, int(result["pt_spent"]),
                                            at=draw.created_at, memo=memo, draw_id=draw.id)
        result["balance_used"], result["balance_short"] = (-e.pt if e else 0), short
        await db.commit()

    project = await db.get(Project, project_id)
    template = project.discord_message_template  # 本文の 1 行目（#384）
    # リスナーの Discord に結果を送る（応答を返した後。失敗しても抽選は取り消さない）
    # Bot: リスナーを作るときに付けた個人チャンネルへ（#115）。試し引きは別の口なので送らない
    if target.listener_id and not target.is_archived and discord_bot.enabled():
        # 「新しく取った景品だけ」（#385）は個人チャンネルだけ。新しい物が無ければ送らない
        new_only = (await db.get(GachaSet, gacha_set_id)).discord_new_only
        listed = discord.new_wins(result) if new_only else result["results"]
        if listed or not new_only:
            background.add_task(discord_bot.send_if_set, project_id, target.id,
                                discord.roll_message(result, discord.full_url(result["share_url"]), listed=listed, template=template),
                                discord.roll_message(result, None, listed=listed, template=template))
    # イベントで選んだチャンネルにも流す（A-2、既定はなし。リンクは付けない）
    if discord_bot.enabled():
        background.add_task(discord_bot.send_feed, project_id, discord.roll_message(result, None, template=template))
    # ウォッチパーティー（C-9、既定はオフ）。試しの引きは別の口なので流さない
    if project.watch_on and project.watch_code:
        background.add_task(watch.publish, project.watch_code, watch.payload(result, summarize_roll_results(result.get("results") or [])))
    await touch_project_used(db, project_id)

    return _roll_out(result, detail)


@router.post("/projects/{project_id}/gacha-sets/{gacha_set_id}/test-roll", response_model=GachaRollResponse)
async def test_roll_gacha(
    project_id: int,
    gacha_set_id: int,
    roll_data: GachaTestRollRequest,
    detail: Optional[str] = FastAPIQuery(None, description="rolls なら 1 連 1 個の一覧も返す"),
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db)
):
    """
    Test roll gacha (no DB writes, results are not saved).
    """
    if not await is_project_owner(db, current_user.id, project_id):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="この操作にはイベントオーナー権限が必要です"
        )

    if roll_data.target_id is None:
        if not (roll_data.name or "").strip():
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="メンバーを選ぶか、名前を入れてください")
        await _set_in_project(db, project_id, gacha_set_id)
    else:
        await _get_roll_target(db, project_id, gacha_set_id, roll_data.target_id)

    q = await _resolve_roll_quantity(db, gacha_set_id, roll_data)
    result = await roll_gacha(
        db=db,
        gacha_set_id=gacha_set_id,
        target_id=roll_data.target_id,
        count=q["count"],
        is_test=True,
        is_free_draw=roll_data.is_free_draw,
        haipos=roll_data.haipos,
        pt_spent=q["pt_spent"],
        create_draw=False,
        comp=roll_data.comp,
        pt_on_first_roll=q["pt_on_first_roll"],  # 引けた分の pt に直すのは本番と同じ（#489・#577）
        pt_leftover=q["pt_leftover"],
        test_name=roll_data.name,
    )

    result["dl_url"] = None
    result["share_url"] = None

    return _roll_out(result, detail)


@router.post("/projects/{project_id}/gacha-sets/{gacha_set_id}/distribution-bonus")
async def use_gacha_distribution_bonus(
    project_id: int,
    gacha_set_id: int,
    roll_data: DistributionBonusRequest,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """Use the distribution boss bonus (Project Owner only)."""
    if not await is_project_owner(db, current_user.id, project_id):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="この操作にはイベントオーナー権限が必要です",
        )

    await use_distribution_bonus(
        db=db,
        project_id=project_id,
        gacha_set_id=gacha_set_id,
        target_id=roll_data.target_id,
    )
    return {"used": True}


# ============== Pity Grant Endpoints ==============

@router.get(
    "/projects/{project_id}/gacha-sets/{gacha_set_id}/pity-grants",
    response_model=GachaPityGrantListResponse,
)
async def list_gacha_pity_grants(
    project_id: int,
    gacha_set_id: int,
    status_filter: str = FastAPIQuery(None, alias="status"),
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    if not await is_project_owner(db, current_user.id, project_id):
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="この操作にはイベントオーナー権限が必要です")

    gacha_set = await get_gacha_set_by_id(db, gacha_set_id)
    if gacha_set is None or gacha_set.project_id != project_id:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="ガチャセットが見つかりません")

    query = (
        select(GachaPityGrant)
        .options(selectinload(GachaPityGrant.prize))
        .where(
            GachaPityGrant.gacha_set_id == gacha_set_id,
            # 取り消した引きの権利（voided、#445）は出さない
            GachaPityGrant.status == "pending" if status_filter == "pending" else GachaPityGrant.status != "voided",
        )
        .order_by(GachaPityGrant.id)
    )
    result = await db.execute(query)
    grants = list(result.scalars().all())
    items = [
        GachaPityGrantResponse(
            id=grant.id,
            gacha_set_id=grant.gacha_set_id,
            target_id=grant.target_id,
            gacha_prize_id=grant.gacha_prize_id,
            status=grant.status,
            granted_at=grant.granted_at,
            created_at=grant.created_at,
        )
        for grant in grants
    ]
    return GachaPityGrantListResponse(items=items, total=len(items))


@router.post(
    "/projects/{project_id}/gacha-sets/{gacha_set_id}/pity-grants/{grant_id}/choose",
    response_model=GachaPityGrantChooseResponse,
)
async def choose_gacha_pity_grant(
    project_id: int,
    gacha_set_id: int,
    grant_id: int,
    choose_data: GachaPityGrantChooseRequest,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    if not await is_project_owner(db, current_user.id, project_id):
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="この操作にはイベントオーナー権限が必要です")

    gacha_set = await get_gacha_set_by_id(db, gacha_set_id)
    if gacha_set is None or gacha_set.project_id != project_id:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="ガチャセットが見つかりません")

    grant = await choose_pity_grant(
        db=db,
        project_id=project_id,
        gacha_set_id=gacha_set_id,
        grant_id=grant_id,
        prize_id=choose_data.prize_id,
    )
    await sync_target_distribution(
        db=db,
        target_id=grant.target_id,
        project_id=project_id,
        file_ids=[grant.prize.file_id] if grant.prize.file_id is not None else [],
        gacha_set_id=gacha_set_id,
    )
    return GachaPityGrantChooseResponse(
        id=grant.id,
        gacha_set_id=grant.gacha_set_id,
        target_id=grant.target_id,
        gacha_prize_id=grant.gacha_prize_id,
        status=grant.status,
        granted_at=grant.granted_at,
    )


# ============== Target Gacha History Endpoints ==============

@router.get("/projects/{project_id}/targets/{target_id}/gacha-summary")
async def get_target_summary(
    project_id: int,
    target_id: int,
    gacha_set_id: Optional[int] = None,
    offset: int = FastAPIQuery(0, ge=0),
    limit: int = FastAPIQuery(200, ge=1, le=1000, description="rolls を何行返すか（#167、続きは next_offset）"),
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db)
):
    """
    Get gacha summary for a target.
    """
    if not await is_project_owner(db, current_user.id, project_id):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="この操作にはイベントオーナー権限が必要です"
        )

    if gacha_set_id is None:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="gacha_set_id を指定してください"
        )

    await _set_in_project(db, project_id, gacha_set_id)
    target = await db.get(Target, target_id)
    if target is None or target.project_id != project_id:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="メンバーが見つかりません")

    summary = await get_target_gacha_summary(db, gacha_set_id, target_id, offset=offset, limit=limit)
    return summary


@router.get("/projects/{project_id}/gacha-sets/{gacha_set_id}/progress")
async def gacha_progress(
    project_id: int,
    gacha_set_id: int,
    target_id: Optional[int] = None,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """回す画面用: そのリスナーのこのガチャの全履歴から、天井の累計（連数・pt）・持っている景品・引切の残り（#122）。
    連数は天井と同じ数え方（ガチャの設定どおり、roll_store.count_paid）。"""
    from sqlalchemy import func
    from app.models.file import File
    from app.models.gacha import GachaPrize
    from app.services import roll_store

    if not await is_project_owner(db, current_user.id, project_id):
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="この操作にはイベントオーナー権限が必要です")
    gs = await db.scalar(select(GachaSet).options(selectinload(GachaSet.prizes)).where(GachaSet.id == gacha_set_id, GachaSet.project_id == project_id))
    if gs is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="ガチャセットが見つかりません")
    if target_id is not None:
        t = await db.get(Target, target_id)
        if t is None or t.project_id != project_id:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="メンバーが見つかりません")

    rolls = pt = 0
    owned: list = []
    if target_id is not None:
        base = (lambda L: L.c.gacha_set_id == gacha_set_id, lambda L: L.c.target_id == target_id)
        rolls = await roll_store.count_paid(db, gacha_set_id, target_id)  # 記録＋取り込みの開始値（#228）
        start = await roll_store.tally(db, gacha_set_id, target_id)
        pt = await roll_store.sum_pt(db, *base) + start.pt_spent
        L = roll_store.lines()
        owned = sorted(set((await db.execute(
            select(L.c.gacha_prize_id).join(GachaPrize, L.c.gacha_prize_id == GachaPrize.id)
            .where(L.c.gacha_set_id == gacha_set_id, L.c.target_id == target_id, GachaPrize.is_lose == False)  # noqa: E712
        )).scalars().all()) | {p.id for p in gs.prizes if p.id in start.prizes and not p.is_lose})

    remaining = None
    if gs.is_exhaustible and (target_id is not None or gs.is_exhaustible_set):
        used = set(await get_set_drawn_prize_ids(db, gacha_set_id)) if gs.is_exhaustible_set else set(owned) | set(
            await get_target_won_prize_ids(db, gacha_set_id, target_id))
        fids = [p.file_id for p in gs.prizes if p.file_id]
        stock = dict((await db.execute(select(File.id, File.stock_quantity).where(File.id.in_(fids)))).all()) if fids else {}
        left = [p for p in gs.prizes if p.id not in used and (p.file_id is None or stock.get(p.file_id) is None or stock[p.file_id] > 0)]
        # 重み 0・確率 0% はふだんの抽選に出ないので残りに数えない（引く時の確かめと同じ、#443）
        remaining = len(_drawable_prizes(gs, await _load_tags_for_set(db, gs), left))
    return {"target_id": target_id, "rolls": int(rolls), "pt_spent": int(pt), "owned_prize_ids": owned, "remaining": remaining}
