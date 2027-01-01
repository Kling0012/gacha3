"""
Gacha engine service for gacha set management and rolling.
Supports both repeatable and exhaustible modes.
Supports weight and fixed probability modes.
"""
import asyncio
import heapq
import itertools
import random
import secrets
import copy
from decimal import Decimal
from datetime import datetime, timezone
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, func, text, insert, update
from sqlalchemy.orm import selectinload
from typing import Optional, List, Dict
from fastapi import HTTPException, status

from app.models.gacha import GachaSet, GachaPrize, GachaDraw, GachaDrawItem, GachaRoll, DeferredPityGrant, GachaPityGrant, GachaSetStatus, DrawMode, ProbabilityMode, PrizeFileOverride
from app.models.target import Target
from app.models.distribution import Distribution
from app.models.distribution import DistributionBonusUse
from app.models.file import File
from app.models.prize_tag import PrizeTag
from app.services.prize_tag import remap_rule_tags
from app.models.project import Project
from app.services import roll_store
from app.services.pt import cost_for_rolls
from app.services.probability_service import (
    calculate_prize_probabilities,
    weighted_random_select,
    weighted_random_select_many,
    validate_gacha_set_probability,
)


def _validate_bundle_settings(
    pt_per_roll: Optional[int],
    bundle_count: Optional[int],
    bundle_price: Optional[int],
) -> None:
    if bundle_price is None:
        return

    bundle = {
        "pt_per_roll": pt_per_roll,
        "bundle_count": bundle_count,
        "bundle_price": bundle_price,
    }
    if bundle_count is None or pt_per_roll is None:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail={
                "bundle": bundle,
                "reason": "Bundle price requires points per roll and bundle count",
            },
        )
    if bundle_count < 2:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail={
                "bundle": bundle,
                "reason": "Bundle must contain at least 2 rolls",
            },
        )
    if bundle_price <= 0:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail={
                "bundle": bundle,
                "reason": "Bundle price must be positive",
            },
        )
    if bundle_price >= pt_per_roll * bundle_count:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail={
                "bundle": bundle,
                "reason": "Bundle price must be lower than the individual roll total",
            },
        )


def effective_bundles(gacha_set) -> List[Dict]:
    """まとめ買いの一覧 [{pt, rolls}]。新しい bundles が無ければ旧い bundle_count/bundle_price の 1 個。"""
    if gacha_set.bundles:
        return [{"pt": int(b["pt"]), "rolls": int(b["rolls"])} for b in gacha_set.bundles]
    if gacha_set.bundle_count and gacha_set.bundle_price:
        return [{"pt": gacha_set.bundle_price, "rolls": gacha_set.bundle_count}]
    return []


def _validate_bundles(pt_per_roll: Optional[int], bundles) -> Optional[List[Dict]]:
    if bundles is None:
        return None
    out = [{"pt": int(b["pt"] if isinstance(b, dict) else b.pt), "rolls": int(b["rolls"] if isinstance(b, dict) else b.rolls)} for b in bundles]
    if len(out) > 5:
        raise HTTPException(status_code=422, detail="まとめ買いは 5 個までです")
    if out and not pt_per_roll:
        raise HTTPException(status_code=422, detail="まとめ買いには 1 回の pt（pt_per_roll）が要ります")
    for b in out:
        if b["rolls"] < 2 or b["pt"] < 1 or b["pt"] >= b["rolls"] * pt_per_roll:
            raise HTTPException(status_code=422, detail=f"損になるまとめ買いです（{b['rolls']} 連 {b['pt']} pt）")
    return out


async def get_gacha_set_by_id(
    db: AsyncSession,
    gacha_set_id: int,
    project_id: Optional[int] = None
) -> Optional[GachaSet]:
    """Get a gacha set by ID, optionally filtering by project."""
    query = select(GachaSet).options(
        selectinload(GachaSet.source_set),
        selectinload(GachaSet.prizes).selectinload(GachaPrize.file),
        selectinload(GachaSet.prizes).selectinload(GachaPrize.tag),
    ).where(GachaSet.id == gacha_set_id)

    if project_id:
        query = query.where(GachaSet.project_id == project_id)

    result = await db.execute(query)
    gs = result.scalar_one_or_none()
    if gs is not None:
        # 連数は数だけ数える（前は全部の行を読んでいた）。画面の roll_count・has_rolls はこれを使う
        gs._roll_count = (await roll_store.set_roll_counts(db, [gs.id])).get(gs.id, 0)
        gs._has_rolls = await roll_store.set_has_rolls(db, gs.id)  # 取り消した引きも数える（4b）
    return gs


async def get_project_gacha_sets(
    db: AsyncSession,
    project_id: int,
    exclude_distributed: bool = False
) -> List[GachaSet]:
    """Get all gacha sets for a project."""
    query = (
        select(GachaSet)
        .options(
            selectinload(GachaSet.prizes).selectinload(GachaPrize.file),
        )
        .where(GachaSet.project_id == project_id)
        .order_by(GachaSet.sort_order, GachaSet.id)
    )
    if exclude_distributed:
        query = query.where(GachaSet.status != GachaSetStatus.DISTRIBUTED.value)
    result = await db.execute(query)
    sets = list(result.scalars().all())
    counts = await roll_store.set_roll_counts(db, [s.id for s in sets])
    drawn = await roll_store.sets_with_rolls(db, [s.id for s in sets])
    for s in sets:
        s._roll_count = counts.get(s.id, 0)
        s._has_rolls = s.id in drawn
    return sets


async def create_gacha_set(
    db: AsyncSession,
    project_id: int,
    name: str,
    draw_mode: str = DrawMode.REPEATABLE.value,
    probability_mode: str = ProbabilityMode.WEIGHT.value,
    description: Optional[str] = None,
    pity_enabled: bool = False,
    pity_count: Optional[int] = None,
    pity_counts_free: bool = False,
    point_ceiling_enabled: bool = False,
    point_ceiling_count: Optional[int] = None,
    pt_per_roll: Optional[int] = None,
    bundle_count: Optional[int] = None,
    bundle_price: Optional[int] = None,
    completion_pt: Optional[int] = None,
    free_roll_count: Optional[int] = None,
    pity_rules: Optional[List[Dict]] = None,
    bundles=None,
    tags: Optional[List[Dict]] = None,
) -> GachaSet:
    """Create a new gacha set with draw mode and probability mode.

    レアリティはこのガチャの物として作る。tags が None なら、イベントのいちばん新しいガチャの物を写す
    （分ける前は新しいガチャも同じレアリティを見ていたので、その見え方を保つ）。天井の決まりがその元の id を
    指していれば、写した先の id に直す。
    """
    from app.services.prize_tag import clone_tags_into_set, remap_rule_tags, rules_for_set, seed_new_set_tags
    _validate_bundle_settings(pt_per_roll, bundle_count, bundle_price)
    bundles = _validate_bundles(pt_per_roll, bundles)
    gacha_set = GachaSet(
        project_id=project_id,
        name=name,
        description=description,
        draw_mode=draw_mode,
        probability_mode=probability_mode,
        pity_enabled=pity_enabled,
        pity_count=pity_count if pity_enabled else None,
        pity_counts_free=pity_counts_free,
        pity_rules=pity_rules,
        point_ceiling_enabled=point_ceiling_enabled,
        point_ceiling_count=point_ceiling_count if point_ceiling_enabled else None,
        pt_per_roll=pt_per_roll,
        bundle_count=bundle_count,
        bundle_price=bundle_price,
        bundles=bundles,
        completion_pt=completion_pt,
        free_roll_count=free_roll_count or 0,
        status=GachaSetStatus.DRAFT.value
    )

    db.add(gacha_set)
    await db.flush()
    if tags is None:
        tag_map = await seed_new_set_tags(db, project_id, gacha_set.id)
        if pity_rules:
            gacha_set.pity_rules = await rules_for_set(db, project_id, gacha_set.id, remap_rule_tags(pity_rules, tag_map))
    else:
        await clone_tags_into_set(db, project_id, gacha_set.id, [dict(t, key=i) for i, t in enumerate(tags)])
    await db.commit()
    await db.refresh(gacha_set, attribute_names=["prizes", "rolls"])

    return gacha_set


async def _clone_set_tags(db: AsyncSession, src: GachaSet, dest: GachaSet) -> Dict[int, int]:
    """元のガチャのレアリティを写した先のガチャの物として作る。元の id → 新しい id。
    元の景品が分ける前の残り（gacha_set_id が空）を指していれば、それも写す。"""
    from app.models.prize_tag import PrizeTag
    from app.services.prize_tag import clone_tags_into_set
    own = (await db.execute(select(PrizeTag).where(PrizeTag.gacha_set_id == src.id).order_by(PrizeTag.sort_order, PrizeTag.id))).scalars().all()
    used = {p.tag_id for p in src.prizes if p.tag_id is not None} - {t.id for t in own}
    extra = (await db.execute(select(PrizeTag).where(PrizeTag.id.in_(used)))).scalars().all() if used else []
    return await clone_tags_into_set(db, dest.project_id, dest.id, [*own, *extra])


def remap_rule_prizes(rules, prize_map: Dict):
    """天井の決まりの中の景品の参照（prize_ids と画面用の ui.prize_id）を写した先の景品の id に直す（#581）。
    どの種類の決まり（every_n・total_count・total_pt・per_draw）も同じ形で持つ。写した先の無い参照はそのまま残す。"""
    if not rules:
        return rules
    out = copy.deepcopy(rules)
    for r in out:
        if not isinstance(r, dict):
            continue
        if r.get("prize_ids"):
            r["prize_ids"] = list(dict.fromkeys(prize_map.get(x, x) for x in r["prize_ids"]))
        ui = r.get("ui")
        if isinstance(ui, dict) and ui.get("prize_id") is not None:
            ui["prize_id"] = prize_map.get(ui["prize_id"], ui["prize_id"])
    return out


async def copy_gacha_set(
    db: AsyncSession,
    source_set_id: int,
    new_name: Optional[str] = None,
    draw_mode: Optional[str] = None,
    project_id: Optional[int] = None,
) -> GachaSet:
    """Copy a gacha set with all its prizes."""
    source_set = await get_gacha_set_by_id(db, source_set_id, project_id)

    if not source_set:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="コピー元のガチャセットが見つかりません"
        )

    # 名前の列（VARCHAR(255)）に収まるよう、元の名前を切ってから「 のコピー」を付ける（#539）
    copy_suffix = " のコピー"
    name_max = GachaSet.__table__.c.name.type.length
    default_name = f"{source_set.name[:name_max - len(copy_suffix)]}{copy_suffix}"

    # Create new set
    new_set = GachaSet(
        project_id=source_set.project_id,
        name=new_name or default_name,
        # 画面の文言に括弧を付けない（#341）。mock.ts と同じ形
        description=source_set.description,
        draw_mode=draw_mode or source_set.draw_mode,
        probability_mode=source_set.probability_mode,
        source_set_id=source_set.id,
        pity_enabled=source_set.pity_enabled,
        pity_count=source_set.pity_count,
        pity_counts_free=source_set.pity_counts_free,
        pity_rules=copy.deepcopy(source_set.pity_rules),
        point_ceiling_enabled=source_set.point_ceiling_enabled,
        point_ceiling_count=source_set.point_ceiling_count,
        pt_per_roll=source_set.pt_per_roll,
        bundle_count=source_set.bundle_count,
        bundle_price=source_set.bundle_price,
        bundles=copy.deepcopy(source_set.bundles),
        show_rates=bool(source_set.show_rates),
        discord_new_only=bool(source_set.discord_new_only),
        completion_pt=source_set.completion_pt,
        pickup_rate=source_set.pickup_rate or 200,
        free_roll_count=source_set.free_roll_count or 0,
        status=GachaSetStatus.DRAFT.value
    )

    db.add(new_set)
    await db.flush()  # Get ID

    # レアリティはガチャごと: 元のガチャのレアリティを全部写す（使っていない物も、並び・色・確率ごと）
    tag_map = await _clone_set_tags(db, source_set, new_set)
    new_set.pity_rules = remap_rule_tags(new_set.pity_rules, tag_map)

    # Copy all prizes
    prize_map = {}
    for prize in source_set.prizes:
        new_prize = prize_map[prize.id] = GachaPrize(
            gacha_set_id=new_set.id,
            file_id=prize.file_id,
            tag_id=tag_map.get(prize.tag_id, prize.tag_id) if prize.tag_id is not None else None,
            name=prize.name,
            description=prize.description,
            weight=prize.weight,
            is_lose=prize.is_lose,
            lose_message=prize.lose_message,
            point_value=prize.point_value,
            is_placeholder=bool(prize.is_placeholder),
            is_pickup=bool(prize.is_pickup),
            comp_eligible=bool(prize.comp_eligible),
            sort_order=prize.sort_order,
        )
        db.add(new_prize)
    await db.flush()
    new_set.pity_rules = remap_rule_prizes(new_set.pity_rules, {old: p.id for old, p in prize_map.items()})

    # メンバーごとのファイル（#383）: 同じイベントの複製はメンバーが同じなので、新しい景品に付け替えて写す
    if prize_map:
        for o in (await db.scalars(select(PrizeFileOverride).where(PrizeFileOverride.gacha_prize_id.in_(list(prize_map))))).all():
            db.add(PrizeFileOverride(gacha_prize_id=prize_map[o.gacha_prize_id].id, target_id=o.target_id, file_id=o.file_id))

    await db.commit()
    new_set = await get_gacha_set_by_id(db, new_set.id)

    return new_set


async def copy_gacha_set_across(
    db: AsyncSession,
    source_set_id: int,
    target_project_id: int,
    user_id: int,
    new_name: Optional[str] = None,
    draw_mode: Optional[str] = None,
) -> GachaSet:
    """別のイベント（同じ配信者）のガチャを、このイベントへコピーする（作るシート）。

    - ファイルはこのイベントの File として写す（実体は共有、在庫は元の値から始める）。同じ元は 1 回だけ写す。
    - レアリティは元のガチャの物を全部、写したガチャの物として作る（ガチャごと、2026-11-27）。
    - 固定確率は元のイベントのレアリティの確率で決まるので、元と同じ確率の重みに写して重み方式にする（D10 と同じ）。
    """
    from app.models.project import Project

    src = await get_gacha_set_by_id(db, source_set_id)
    src_project = await db.get(Project, src.project_id) if src else None
    if not src or not src_project or src_project.created_by != user_id:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="コピー元のガチャセットが見つかりません")

    new_set = await copy_loaded_set_across(db, src, target_project_id, user_id, new_name, draw_mode)
    await db.commit()
    return await get_gacha_set_by_id(db, new_set.id)


async def copy_loaded_set_across(
    db: AsyncSession,
    src: GachaSet,
    target_project_id: int,
    user_id: int,
    new_name: Optional[str] = None,
    draw_mode: Optional[str] = None,
) -> GachaSet:
    """copy_gacha_set_across の中身。読み込んで持ち主を確かめた src を受け取り、commit しない（#356 の取り込みが 1 つの取引で使う）。"""
    from app.models.file import File
    from app.models.prize_tag import PrizeTag
    from app.models.project import Project
    from app.services.probability_service import calculate_prize_probabilities

    prizes = list(src.prizes)
    src_tag_ids = {p.tag_id for p in prizes if p.tag_id is not None}
    src_tags = {t.id: t for t in (await db.execute(select(PrizeTag).where(PrizeTag.id.in_(src_tag_ids)))).scalars().all()} if src_tag_ids else {}
    fixed = bool(src.is_fixed_probability)
    weights = {p.id: p.weight for p in prizes}
    if fixed:
        probs = calculate_prize_probabilities(src, prizes, src_tags, pickup=False)  # ピックアップは写した先でも掛かる（#381）
        if probs and sum(probs.values()) > 0:
            weights = {p.id: int(round(float(probs.get(p.id, 0)) * 10000)) for p in prizes}


    # ファイル: 同じ配信者なら景品ライブラリの同じ File をそのまま使う（景品は全体の持ち物、2026-11-22）。
    # 別の配信者のガチャからのときだけ、実体を共有する File をこちらのライブラリに作る
    src_file_ids = {p.file_id for p in prizes if p.file_id is not None}
    file_map = {}
    dest_owner = await db.scalar(select(Project.created_by).where(Project.id == target_project_id))
    if src_file_ids:
        for f in (await db.execute(select(File).where(File.id.in_(src_file_ids)))).scalars().all():
            same = f if f.owner_id == dest_owner else None
            if same is None and f.file_type == 'file' and f.file_path:
                same = await db.scalar(select(File).where(File.owner_id == dest_owner, File.file_path == f.file_path))
            if same is None:
                same = File(project_id=target_project_id, filename=f.filename, original_name=f.original_name, file_path=f.file_path,
                            file_size=f.file_size, mime_type=f.mime_type, uploaded_by=user_id, file_type=f.file_type,
                            text_content=f.text_content, stock_quantity=f.stock_quantity)
                db.add(same)
                await db.flush()
            file_map[f.id] = same.id

    new_set = GachaSet(
        project_id=target_project_id,
        name=new_name or src.name,
        description=src.description,
        draw_mode=draw_mode or src.draw_mode,
        probability_mode="weight" if fixed else src.probability_mode,
        pity_enabled=src.pity_enabled,
        pity_count=src.pity_count,
        pity_counts_free=src.pity_counts_free,
        pity_rules=copy.deepcopy(src.pity_rules),
        point_ceiling_enabled=src.point_ceiling_enabled,
        point_ceiling_count=src.point_ceiling_count,
        pt_per_roll=src.pt_per_roll,
        bundle_count=src.bundle_count,
        bundle_price=src.bundle_price,
        bundles=copy.deepcopy(src.bundles),
        show_rates=bool(src.show_rates),
        discord_new_only=bool(src.discord_new_only),
        completion_pt=src.completion_pt,
        pickup_rate=src.pickup_rate or 200,
        free_roll_count=src.free_roll_count or 0,
        status=GachaSetStatus.DRAFT.value,
    )
    db.add(new_set)
    await db.flush()
    # レアリティはガチャごと: 元のガチャのレアリティを写したガチャの物として作る（2026-11-27）
    tag_map = await _clone_set_tags(db, src, new_set)
    new_set.pity_rules = remap_rule_tags(new_set.pity_rules, tag_map)
    copied = {}
    for p in prizes:
        copied[p.id] = GachaPrize(gacha_set_id=new_set.id, file_id=file_map.get(p.file_id), tag_id=tag_map.get(p.tag_id),
                                  name=p.name, description=p.description, weight=weights.get(p.id, p.weight), is_lose=p.is_lose,
                                  lose_message=p.lose_message, point_value=p.point_value, is_placeholder=bool(p.is_placeholder),
                                  is_pickup=bool(p.is_pickup), comp_eligible=bool(p.comp_eligible), sort_order=p.sort_order)
        db.add(copied[p.id])
    await db.flush()
    new_set.pity_rules = remap_rule_prizes(new_set.pity_rules, {old: np.id for old, np in copied.items()})
    return new_set


async def update_gacha_set(
    db: AsyncSession,
    gacha_set_id: int,
    name: Optional[str] = None,
    description: Optional[str] = None,
    draw_mode: Optional[str] = None,
    probability_mode: Optional[str] = None,
    pity_enabled: Optional[bool] = None,
    pity_count: Optional[int] = None,
    pity_counts_free: Optional[bool] = None,
    point_ceiling_enabled: Optional[bool] = None,
    point_ceiling_count: Optional[int] = None,
    pt_per_roll: Optional[int] = None,
    bundle_count: Optional[int] = None,
    bundle_price: Optional[int] = None,
    completion_pt: Optional[int] = None,
    free_roll_count: Optional[int] = None,
    pity_rules: Optional[List[Dict]] = None,
    project_id: Optional[int] = None,
    pickup_rate: Optional[int] = None,
    bundles=None,
    explicit: Optional[set] = None,
) -> GachaSet:
    """Update a gacha set. Only allowed if no rolls exist."""
    gacha_set = await get_gacha_set_by_id(db, gacha_set_id, project_id)

    if not gacha_set:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="ガチャセットが見つかりません"
        )

    # 回した後でも値段（1 回の pt・まとめ買い・コンプ）と見せ方は変えられる（#143、11/21 16:12 利用者決定）。
    # pt は引いたときに GachaRoll.pt_spent へ記録するので、前に引いた人の記録は変わらない。
    PRICE_OK = {"name", "description", "show_rates", "discord_new_only", "pt_per_roll", "bundle_count", "bundle_price", "bundles", "completion_pt"}
    price_only = bool(explicit) and set(explicit) <= PRICE_OK

    # Check if there are any rolls
    if not price_only and await roll_store.set_has_rolls(db, gacha_set.id):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="既にガチャ実行履歴があるため編集できません。複製して新しいセットを作成してください。"
        )

    _validate_bundle_settings(
        pt_per_roll if pt_per_roll is not None else gacha_set.pt_per_roll,
        bundle_count if bundle_count is not None else gacha_set.bundle_count,
        bundle_price if bundle_price is not None else gacha_set.bundle_price,
    )

    if name is not None:
        gacha_set.name = name
    if description is not None:
        gacha_set.description = description
    if draw_mode is not None:
        gacha_set.draw_mode = draw_mode
    if pity_enabled is not None:
        gacha_set.pity_enabled = pity_enabled
    if pity_count is not None:
        gacha_set.pity_count = pity_count
    if pity_counts_free is not None:
        gacha_set.pity_counts_free = pity_counts_free
    if pity_rules is not None:
        # レアリティはガチャごと: ほかのガチャのレアリティを指されたら、このガチャの同じ名前の物に合わせる
        from app.services.prize_tag import rules_for_set
        gacha_set.pity_rules = await rules_for_set(db, gacha_set.project_id, gacha_set.id, pity_rules)
    if pity_enabled is False:
        gacha_set.pity_count = None
    if probability_mode is not None:
        gacha_set.probability_mode = probability_mode
    if point_ceiling_enabled is not None:
        gacha_set.point_ceiling_enabled = point_ceiling_enabled
    if point_ceiling_count is not None:
        gacha_set.point_ceiling_count = point_ceiling_count
    if point_ceiling_enabled is False:
        gacha_set.point_ceiling_count = None
    if pt_per_roll is not None:
        gacha_set.pt_per_roll = pt_per_roll
    if bundle_count is not None:
        gacha_set.bundle_count = bundle_count
    if bundle_price is not None:
        gacha_set.bundle_price = bundle_price
    if bundles is not None:
        gacha_set.bundles = _validate_bundles(
            pt_per_roll if pt_per_roll is not None else gacha_set.pt_per_roll, bundles
        )
    if completion_pt is not None:
        gacha_set.completion_pt = completion_pt
    if free_roll_count is not None:
        gacha_set.free_roll_count = free_roll_count
    if pickup_rate is not None:
        gacha_set.pickup_rate = pickup_rate

    # PATCH で null を明示した項目は外す（None は「送られていない」と区別できないため）
    for field in explicit or ():
        if field in ("description", "pity_count", "point_ceiling_count", "pt_per_roll", "completion_pt") and locals().get(field) is None:
            setattr(gacha_set, field, None)
        elif field == "free_roll_count" and free_roll_count is None:
            gacha_set.free_roll_count = 0
        elif field == "bundles" and bundles is None:
            gacha_set.bundles = None
            gacha_set.bundle_count = None
            gacha_set.bundle_price = None
        elif field == "pity_rules" and pity_rules is None:
            gacha_set.pity_rules = None
    if bundles is not None:
        # 新しい形で送られたら旧い 1 個の形は捨てる（二重に数えない）
        gacha_set.bundle_count = None
        gacha_set.bundle_price = None

    await db.commit()
    await db.refresh(gacha_set, attribute_names=["prizes", "rolls"])

    return gacha_set


async def add_gacha_prize(
    db: AsyncSession,
    gacha_set_id: int,
    name: Optional[str],
    weight: int,
    file_id: Optional[int] = None,
    description: Optional[str] = None,
    is_lose: bool = False,
    lose_message: Optional[str] = None,
    tag_id: Optional[int] = None,
    point_value: int = 0
) -> GachaPrize:
    """Add a prize to a gacha set."""
    gacha_set = await get_gacha_set_by_id(db, gacha_set_id)
    if not gacha_set:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="ガチャセットが見つかりません"
        )

    if gacha_set.status == GachaSetStatus.DISTRIBUTED.value or await roll_store.set_has_rolls(db, gacha_set.id):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="終了したか、もう回したガチャには景品を追加できません。複製して新しいガチャを作ってください"
        )

    normalized_name = name.strip() if name else ""
    file = None

    if is_lose:
        normalized_name = normalized_name or "ハズレ"
    else:
        if file_id is not None:
            file = await db.get(File, file_id)
            if not file or file.owner_id != await _set_owner(db, gacha_set):
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail="ファイルが見つかりません"
                )
        if not normalized_name:
            if not file:
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail="景品名を省略する場合はファイルを選択してください"
                )
            normalized_name = file.original_name

    prize = GachaPrize(
        gacha_set_id=gacha_set_id,
        file_id=file_id if not is_lose else None,
        tag_id=tag_id,
        name=normalized_name,
        description=description,
        weight=weight,
        is_lose=is_lose,
        lose_message=lose_message,
        point_value=point_value,
        is_placeholder=(not is_lose and file_id is None),
    )

    db.add(prize)
    await db.commit()
    await db.refresh(prize)

    return prize


async def delete_gacha_prize(
    db: AsyncSession,
    gacha_set_id: int,
    prize_id: int
) -> bool:
    """Delete a prize from a gacha set. Only allowed if no rolls exist."""
    gacha_set = await get_gacha_set_by_id(db, gacha_set_id)

    if not gacha_set:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="ガチャセットが見つかりません"
        )

    # Check if there are any rolls
    if await roll_store.set_has_rolls(db, gacha_set.id):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="既にガチャ実行履歴があるため景品を削除できません"
        )

    prize = await db.get(GachaPrize, prize_id)
    if not prize or prize.gacha_set_id != gacha_set_id:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="景品が見つかりません"
        )

    await db.delete(prize)
    await db.commit()

    return True


async def delete_gacha_set(
    db: AsyncSession,
    gacha_set_id: int,
    project_id: int
) -> bool:
    """Delete a gacha set and its related history."""
    gacha_set = await get_gacha_set_by_id(db, gacha_set_id, project_id=project_id)

    if not gacha_set:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="ガチャセットが見つかりません"
        )

    pity_grants = await db.execute(
        select(GachaPityGrant).where(GachaPityGrant.gacha_set_id == gacha_set_id)
    )
    for grant in pity_grants.scalars().all():
        await db.delete(grant)

    deferred_grants = await db.execute(
        select(DeferredPityGrant).where(DeferredPityGrant.gacha_set_id == gacha_set_id)
    )
    for grant in deferred_grants.scalars().all():
        await db.delete(grant)

    from sqlalchemy import delete as sa_delete
    from app.models.gacha import GachaDrawItem
    from app.models.gacha import GachaDrawLog
    # 履歴から直した記録（A-1）はこのガチャの引きを指しているので、先に消す
    await db.execute(sa_delete(GachaDrawLog).where(GachaDrawLog.draw_id.in_(select(GachaDraw.id).where(GachaDraw.gacha_set_id == gacha_set_id))))
    await db.execute(sa_delete(GachaRoll).where(GachaRoll.gacha_set_id == gacha_set_id))
    await db.execute(sa_delete(GachaDrawItem).where(GachaDrawItem.gacha_set_id == gacha_set_id))
    # 取り消した引きの pt の消費は、引きを消すと数え直されるので先に消す（#561）
    from app.services.pt_balance import delete_voided_draw_entries
    await delete_voided_draw_entries(db, [gacha_set_id])

    draws = await db.execute(
        select(GachaDraw).where(GachaDraw.gacha_set_id == gacha_set_id)
    )
    for draw in draws.scalars().all():
        await db.delete(draw)

    distributions = await db.execute(
        select(Distribution).where(Distribution.gacha_set_id == gacha_set_id)
    )
    for distribution in distributions.scalars().all():
        await db.delete(distribution)

    # Delete prizes before the set
    for prize in gacha_set.prizes:
        await db.delete(prize)
    await db.flush()

    # このガチャのレアリティも一緒に消す（ほかのガチャの景品は指していない）
    from app.models.prize_tag import PrizeTag
    await db.execute(sa_delete(PrizeTag).where(PrizeTag.gacha_set_id == gacha_set_id))

    # このガチャをコピー元にしているガチャ（ほかのイベントへのコピーを含む）は、コピー元の印だけ空にする（#446）
    from sqlalchemy import update as sa_update
    await db.execute(sa_update(GachaSet).where(GachaSet.source_set_id == gacha_set_id).values(source_set_id=None))

    await db.delete(gacha_set)
    await db.commit()

    return True


async def update_gacha_set_status(
    db: AsyncSession,
    gacha_set_id: int,
    new_status: str
) -> GachaSet:
    """Update the status of a gacha set.
    
    When activating (DRAFT -> ACTIVE), validates fixed probability mode if configured.
    """
    gacha_set = await get_gacha_set_by_id(db, gacha_set_id)

    if not gacha_set:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="ガチャセットが見つかりません"
        )

    # Validate fixed probability mode when activating
    if new_status == GachaSetStatus.ACTIVE.value and gacha_set.is_fixed_probability:
        tags_dict = await _load_tags_for_set(db, gacha_set)
        validation = validate_gacha_set_probability(gacha_set, list(gacha_set.prizes), tags_dict)
        if not validation.is_valid:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="固定確率モードの設定が不正のためアクティブ化できません: " + "; ".join(validation.errors)
            )

    gacha_set.status = new_status

    if new_status == GachaSetStatus.DISTRIBUTED.value:
        gacha_set.distributed_at = datetime.now(timezone.utc)

    await db.commit()
    await db.refresh(gacha_set)

    return gacha_set


async def get_target_won_prize_ids(
    db: AsyncSession,
    gacha_set_id: int,
    target_id: int
) -> set[int]:
    """Get list of prize IDs that target has already won (for exhaustible mode)."""
    L = roll_store.lines()
    result = await db.execute(
        select(L.c.gacha_prize_id)
        .where(
            L.c.gacha_set_id == gacha_set_id,
            L.c.target_id == target_id
        )
        .distinct()  # 使う側は「入っているか」だけ（#167: 1 万行を全部持ってこない）
    )
    # 取り込みの開始値で出ている景品も（#228）
    return {row[0] for row in result.fetchall()} | set((await roll_store.tally(db, gacha_set_id, target_id)).prizes)


async def get_set_drawn_prize_ids(
    db: AsyncSession,
    gacha_set_id: int
) -> set[int]:
    """Get list of prize IDs already drawn in this set (for exhaustible mode)."""
    L = roll_store.lines()
    result = await db.execute(
        select(L.c.gacha_prize_id)
        .where(L.c.gacha_set_id == gacha_set_id)
        .distinct()
    )
    # 取り込みの開始値で出ている景品も（全員の分、#228）
    return {row[0] for row in result.fetchall()} | set((await roll_store.tally(db, gacha_set_id, None, everyone=True)).prizes)


async def _exhaust_drawn_prize_ids(db: AsyncSession, gacha_set: GachaSet, target_id: int) -> set[int]:
    """引切でもう出た景品（全体は全員の分、メンバーごとはその人の分）。くり返しは空（#535）。"""
    if gacha_set.is_exhaustible_set:
        return await get_set_drawn_prize_ids(db, gacha_set.id)
    if gacha_set.is_exhaustible_target:
        return await get_target_won_prize_ids(db, gacha_set.id, target_id)
    return set()


async def _acquire_gacha_set_lock(db: AsyncSession, gacha_set_id: int) -> None:
    if db.bind is not None and db.bind.dialect.name == "postgresql":
        await db.execute(
            text("SELECT pg_advisory_xact_lock(:ns, :id)"),
            {"ns": 1, "id": gacha_set_id},
        )


async def _get_target_owned_pity_identifiers(
    db: AsyncSession,
    gacha_set_id: int,
    target_id: Optional[int],
) -> tuple[set[int], set[int]]:
    L = roll_store.lines()
    result = await db.execute(
        select(GachaPrize.id, GachaPrize.file_id)
        .join(L, L.c.gacha_prize_id == GachaPrize.id)
        .where(
            L.c.gacha_set_id == gacha_set_id,  # そのガチャで持っている物だけ（#124-1）
            L.c.target_id == target_id,
            GachaPrize.is_lose == False,
        )
        .distinct()
    )
    rows = list(result.fetchall())
    # 取り込みの開始値で出ている景品も持っている物（#228）
    start = set((await roll_store.tally(db, gacha_set_id, target_id)).prizes)
    if start:
        rows += (await db.execute(select(GachaPrize.id, GachaPrize.file_id).where(
            GachaPrize.id.in_(start), GachaPrize.gacha_set_id == gacha_set_id, GachaPrize.is_lose == False))).all()  # noqa: E712
    prize_ids = set()
    file_ids = set()
    for prize_id, file_id in rows:
        prize_ids.add(prize_id)
        if file_id is not None:
            file_ids.add(file_id)
    return prize_ids, file_ids


async def create_choice_pity_grant(
    db: AsyncSession,
    gacha_set: GachaSet,
    target_id: int,
) -> GachaPityGrant:
    await _acquire_gacha_set_lock(db, gacha_set.id)
    # gacha_prize_id は選ぶまでの仮の値（choose で置き換える）。every_n などで何件も出来る
    # 在庫は選ぶ時に確かめるので、ここでは見ない（当たりが全部売り切れでも権利は残す、#572）
    prize = next((prize for prize in gacha_set.prizes if not prize.is_lose), None)
    if prize is None:
        raise ValueError("当たりの景品が無いガチャでは交換の権利を作れません")

    grant = GachaPityGrant(
        gacha_set_id=gacha_set.id,
        target_id=target_id,
        gacha_prize_id=prize.id,
    )
    db.add(grant)
    await db.flush()
    return grant


async def count_pending_choice_pity_grants(
    db: AsyncSession,
    gacha_set_id: int,
    target_id: int,
) -> int:
    return await db.scalar(
        select(func.count(GachaPityGrant.id)).where(
            GachaPityGrant.gacha_set_id == gacha_set_id,
            GachaPityGrant.target_id == target_id,
            GachaPityGrant.status == "pending",
        )
    ) or 0


async def choose_pity_grant(
    db: AsyncSession,
    project_id: int,
    gacha_set_id: int,
    grant_id: int,
    prize_id: int,
) -> GachaPityGrant:
    await _acquire_gacha_set_lock(db, gacha_set_id)
    grant_result = await db.execute(
        select(GachaPityGrant)
        .where(GachaPityGrant.id == grant_id)
        .with_for_update()
    )
    grant = grant_result.scalar_one_or_none()
    if grant is None or grant.gacha_set_id != gacha_set_id:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="天井付与が見つかりません")
    if grant.status != "pending":
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="この天井付与は既に決定済みです")

    prize_result = await db.execute(
        select(GachaPrize)
        .options(selectinload(GachaPrize.file))
        .where(GachaPrize.id == prize_id)
    )
    prize = prize_result.scalar_one_or_none()
    if (
        prize is None
        or prize.gacha_set_id != gacha_set_id
        or prize.is_lose
        or (prize.file_id is not None and (
            prize.file is None
            or prize.file.owner_id != await db.scalar(select(Project.created_by).where(Project.id == project_id))))
    ):
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail="選択できない景品です")
    # 引切はふだんの抽選と同じく、もう出た景品は渡さない（全体はほかの人の分も、メンバーごとはその人の分、#535）
    if prize_id in await _exhaust_drawn_prize_ids(db, await db.get(GachaSet, gacha_set_id), grant.target_id):
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="引切型なので、この景品はもう出ています")

    # 仮置き（ファイル未設定）の景品も選べる。在庫はファイルごとなので、ファイルがある時だけ数える
    if prize.file_id is not None:
        file_result = await db.execute(
            select(File).where(File.id == prize.file_id).with_for_update()
        )
        selected_file = file_result.scalar_one_or_none()
        if selected_file is None or selected_file.stock_quantity is not None and selected_file.stock_quantity <= 0:
            raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail="景品の在庫がありません")
        if selected_file.stock_quantity is not None:
            selected_file.stock_quantity -= 1

    grant.gacha_prize_id = prize_id
    grant.status = "granted"
    grant.granted_at = datetime.now(timezone.utc)
    # 選んだ景品を天井の 1 回として記録する（受け取りページ・履歴はここから出る。累計の連数には数えない）
    # 古い形では引きの無い 1 行だった。新しい形では kind="pity" の引き（累計の連数・コンプの扱いは同じ）
    last = await roll_store.max_roll_number(db, gacha_set_id, grant.target_id)
    delivered = await roll_store.write_draw(db, gacha_set_id=gacha_set_id, target_id=grant.target_id, kind="pity", rolls=[dict(
        gacha_prize_id=prize_id, roll_number=last + 1, is_pity=True, is_free_draw=False, is_comp=False, pt_spent=0)])
    grant.granted_draw_id = delivered.id  # この引きを取り消したら権利を交換待ちに戻す（#573）
    await db.flush()
    await db.refresh(grant)
    return grant


async def defer_pity_prizes(
    db: AsyncSession,
    gacha_set_id: int,
    target_id: int,
    prizes: List[GachaPrize],
) -> List[DeferredPityGrant]:
    await _acquire_gacha_set_lock(db, gacha_set_id)
    owned_prize_ids, owned_file_ids = await _get_target_owned_pity_identifiers(db, gacha_set_id, target_id)
    result = await db.execute(
        select(DeferredPityGrant).where(
            DeferredPityGrant.gacha_set_id == gacha_set_id,
            DeferredPityGrant.target_id == target_id,
        )
    )
    existing = {row.gacha_prize_id: row for row in result.scalars().all()}
    grants: List[DeferredPityGrant] = []
    seen_prize_ids = set()

    for prize in prizes:
        if prize.id in seen_prize_ids:
            continue
        if prize.id in owned_prize_ids or prize.file_id in owned_file_ids:
            continue
        old = existing.get(prize.id)
        if old is not None:
            if old.status == "voided":
                # 取り消した引きの分（#445）。同じ景品は 1 行だけなので、その行を今回の分として使い直す
                seen_prize_ids.add(prize.id)
                old.status = "pending"
                grants.append(old)
            continue
        seen_prize_ids.add(prize.id)
        grant = DeferredPityGrant(
            gacha_set_id=gacha_set_id,
            target_id=target_id,
            gacha_prize_id=prize.id,
        )
        db.add(grant)
        grants.append(grant)

    if grants:
        await db.flush()
    return grants


async def process_deferred_pity_grants(
    db: AsyncSession,
    gacha_set_id: int,
    target_id: int,
) -> dict:
    await _acquire_gacha_set_lock(db, gacha_set_id)
    result = await db.execute(
        select(DeferredPityGrant)
        .where(
            DeferredPityGrant.gacha_set_id == gacha_set_id,
            DeferredPityGrant.target_id == target_id,
            DeferredPityGrant.status == "pending",
        )
        .order_by(DeferredPityGrant.id)
        .with_for_update()
    )
    grants = list(result.scalars().all())
    if not grants:
        return {"granted_count": 0, "pending_count": 0, "granted_file_ids": []}

    prize_ids = [grant.gacha_prize_id for grant in grants]
    prize_result = await db.execute(
        select(GachaPrize).where(GachaPrize.id.in_(prize_ids))
    )
    prizes = {prize.id: prize for prize in prize_result.scalars().all()}
    missing_prize_ids = set(prize_ids) - set(prizes)
    if missing_prize_ids:
        raise ValueError(f"Deferred pity prizes not found: {sorted(missing_prize_ids)}")

    file_ids = sorted({
        prize.file_id
        for prize in prizes.values()
        if prize.file_id is not None
    })
    files = {}
    if file_ids:
        file_result = await db.execute(
            select(File).where(File.id.in_(file_ids)).with_for_update()
        )
        files = {file.id: file for file in file_result.scalars().all()}
        missing_file_ids = set(file_ids) - set(files)
        if missing_file_ids:
            raise ValueError(f"Deferred pity files not found: {sorted(missing_file_ids)}")

    owned_prize_ids, owned_file_ids = await _get_target_owned_pity_identifiers(db, gacha_set_id, target_id)
    # 引切でもう出た景品（全体はほかの人が引いた分も）。渡さず、在庫切れと同じく持ち越しのまま（#535）
    drawn_prize_ids = await _exhaust_drawn_prize_ids(db, await db.get(GachaSet, gacha_set_id), target_id)
    current_count = await roll_store.count_rolls(
        db, lambda L: L.c.gacha_set_id == gacha_set_id, lambda L: L.c.target_id == target_id)
    next_roll_number = int(current_count) + 1
    grant_rolls: List[dict] = []
    delivered: List[DeferredPityGrant] = []
    granted_file_ids: List[int] = []
    now = datetime.now(timezone.utc)

    for grant in grants:
        grant.attempts = (grant.attempts or 0) + 1
        prize = prizes[grant.gacha_prize_id]
        already_owned = (
            prize.id in owned_prize_ids
            or (prize.file_id is not None and prize.file_id in owned_file_ids)
        )
        file = files.get(prize.file_id)
        out_of_stock = (
            prize.file_id is not None
            and file is not None
            and file.stock_quantity is not None
            and file.stock_quantity <= 0
        )

        if already_owned:
            grant.status = "granted"
            grant.granted_at = now
            continue
        if out_of_stock or prize.id in drawn_prize_ids:
            continue

        grant_rolls.append(dict(gacha_prize_id=prize.id, roll_number=next_roll_number, is_pity=True,
                                is_free_draw=False, is_comp=False, pt_spent=0))
        next_roll_number += 1
        grant.status = "granted"
        grant.granted_at = now
        delivered.append(grant)
        if file is not None and file.stock_quantity is not None:
            file.stock_quantity -= 1
        if prize.file_id is not None:
            granted_file_ids.append(prize.file_id)
            owned_file_ids.add(prize.file_id)
        owned_prize_ids.add(prize.id)

    pending_count = sum(grant.status == "pending" for grant in grants)
    draw = await roll_store.write_draw(db, gacha_set_id=gacha_set_id, target_id=target_id, kind="pity", rolls=grant_rolls)
    for grant in delivered:
        grant.granted_draw_id = draw.id  # この引きを取り消したら持ち越しを pending に戻す（#604）
    await db.commit()
    return {
        "granted_count": len(grants) - pending_count,
        "pending_count": pending_count,
        "granted_file_ids": granted_file_ids,
    }


async def _load_tags_for_set(db: AsyncSession, gacha_set: GachaSet) -> Dict[int, PrizeTag]:
    """Load tags used by prizes in a gacha set as a dict {tag_id: PrizeTag}."""
    tag_ids = {p.tag_id for p in gacha_set.prizes if p.tag_id is not None}
    if not tag_ids:
        return {}
    result = await db.execute(
        select(PrizeTag).where(PrizeTag.id.in_(tag_ids))
    )
    return {tag.id: tag for tag in result.scalars().all()}


async def _load_stock_files_for_roll(
    db: AsyncSession,
    gacha_set: GachaSet,
    is_test: bool,
) -> Dict[int, File]:
    """Load prize files used for stock checks. Non-test rolls lock the rows."""
    prize_file_ids = sorted({
        prize.file_id
        for prize in gacha_set.prizes
        if not prize.is_lose and prize.file_id is not None
    })
    if not prize_file_ids:
        return {}

    query = (
        select(File)
        .where(
            File.owner_id == select(Project.created_by).where(Project.id == gacha_set.project_id).scalar_subquery(),
            File.id.in_(prize_file_ids),
        )
    )
    if not is_test:
        query = query.with_for_update()

    result = await db.execute(query)
    return {file.id: file for file in result.scalars().all()}


async def _set_owner(db: AsyncSession, gacha_set: GachaSet) -> Optional[int]:
    """ガチャのイベントの配信者（景品ライブラリの持ち主）。"""
    return await db.scalar(select(Project.created_by).where(Project.id == gacha_set.project_id))


def apply_per_draw_pity(
    draws: List[Dict],
    rules: List[Dict],
    replacement_prizes: List[Dict],
) -> List[Dict]:
    """Apply per-draw pity rules to a batch of drawn results."""
    results = [dict(draw) for draw in draws]

    for rule in sorted(rules, key=lambda item: item["index"]):
        draw_count = rule["draw_count"]
        minimum_count = rule["minimum_count"]
        tag_ids = set(rule["tag_ids"])
        window = results[-draw_count:]
        qualifying_count = sum(item["tag_id"] in tag_ids for item in window)
        missing_count = minimum_count - qualifying_count
        if len(results) < draw_count or missing_count <= 0:
            continue

        replacement_candidates = [
            replacement
            for replacement in replacement_prizes
            if replacement["tag_id"] in tag_ids
        ]
        replacement_index = 0
        for result in window[max(0, draw_count - minimum_count):]:
            if missing_count == 0 or replacement_index >= len(replacement_candidates):
                break
            if result["tag_id"] in tag_ids:
                continue

            replacement = replacement_candidates[replacement_index]
            replacement_index += 1
            missing_count -= 1
            result.update(replacement)
            result["is_pity"] = True
            result["pity_rule_index"] = rule["index"]

    return results


def apply_every_n_pity(
    draws: List[Dict],
    rules: List[Dict],
    bonus_prizes: List[Dict],
    cumulative_pull_count: int,
) -> List[Dict]:
    """Apply every-n pity rules to a batch of drawn results."""
    results = [dict(draw) for draw in draws]
    total_pull_count = cumulative_pull_count + len(draws)
    last_roll_number = max(
        (draw["roll_number"] for draw in draws),
        default=cumulative_pull_count,
    )
    bonus_index = 0

    for rule in sorted(rules, key=lambda item: item["index"]):
        every_n = rule["every_n"]
        crossing_count = (total_pull_count // every_n) - (cumulative_pull_count // every_n)
        if cumulative_pull_count == 0 and len(draws) > every_n:
            crossing_count += 1

        for _ in range(crossing_count):
            if bonus_index >= len(bonus_prizes):
                break

            bonus = dict(bonus_prizes[bonus_index])
            bonus_index += 1
            last_roll_number += 1
            bonus["roll_number"] = last_roll_number
            bonus["is_pity"] = True
            bonus["pity_rule_index"] = rule["index"]
            results.append(bonus)

    return results


def apply_total_count_pity(
    draws: List[Dict],
    rules: List[Dict],
    bonus_prizes: List[Dict],
    cumulative_pull_count: int,
) -> List[Dict]:
    """Apply total-count pity rules: add one bonus once when the cumulative
    pull count first reaches the rule's total_count threshold."""
    results = [dict(draw) for draw in draws]
    total_pull_count = cumulative_pull_count + len(draws)
    last_roll_number = max(
        (draw["roll_number"] for draw in draws),
        default=cumulative_pull_count,
    )
    bonus_index = 0

    for rule in sorted(rules, key=lambda item: item["index"]):
        total_count = rule["total_count"]
        if not total_count or total_count <= 0:
            continue
        if cumulative_pull_count >= total_count or total_pull_count < total_count:
            continue
        if bonus_index >= len(bonus_prizes):
            break

        bonus = dict(bonus_prizes[bonus_index])
        bonus_index += 1
        last_roll_number += 1
        bonus["roll_number"] = last_roll_number
        bonus["is_pity"] = True
        bonus["pity_rule_index"] = rule["index"]
        results.append(bonus)

    return results


_YIELD_EVERY = 2000


async def _yield_loop() -> None:
    """ほかの要求に順番を譲る（抽選のループは CPU だけで await が無いので、1 万連だと他の人が待たされた）。"""
    await asyncio.sleep(0)


def _pick(candidates: List[GachaPrize], pickup_rate: int = 200) -> Optional[GachaPrize]:
    if not candidates:
        return None
    # ピックアップは w·f（#381）。ピックアップが無ければ今と同じ整数の重み
    weights = [max(0, p.weight or 0) * (pickup_rate / 100 if p.is_pickup and not p.is_lose else 1) for p in candidates]
    if sum(weights) <= 0:  # 重み 0 だけ（天井で名指し）なら等しく
        return random.choice(candidates)
    return random.choices(candidates, weights=weights)[0]


def apply_pity_rules(
    gacha_set: GachaSet,
    results: List[Dict],
    paid_count: int,
    cum_before: int,
    cum_after: int,
    pt_before: int,
    pt_after: int,
    won_prize_ids: set,
    has_stock,
    free_count: int = 0,
):
    """pity_rules を今回の引きに当てる。(rule, (置き換える results の位置 or None=追加, 景品)) を順に返す。

    - per_draw: 今回実際に引けた有料の回数（include_haipos なら引けた配ポスの回数も足す）が draw_count 以上なら、tag_ids の景品を minimum_count 個以上にする（足りない分は後ろから置き換え）
    - every_n: 累計が every_n の倍数をまたぐたびに quantity 個を追加
    - total_count: 累計が total_count（n）を初めてまたいだ時に quantity 個を追加
    - reward=choice（per_draw 以外）は景品を決めず ("choice", None) を返す（呼び出し側で pending の grant に）
    - total_pt: 累計の pt が n を初めてまたいだ時に quantity 個を追加
    候補は prize_ids、無ければ tag_ids の景品、どちらも無ければハズレ以外の全部。
    """
    taken = set(won_prize_ids)

    def candidates(rule):
        ids = set(rule.get("prize_ids") or [])
        tags = set(rule.get("tag_ids") or [])
        out = []
        for p in gacha_set.prizes:
            if p.is_lose or not has_stock(p) or p.id in taken:
                continue
            if ids and p.id not in ids:
                continue
            if not ids and tags and p.tag_id not in tags:
                continue
            out.append(p)
        return out

    def take(rule):
        p = _pick(candidates(rule), gacha_set.pickup_rate or 200)
        if p is not None and gacha_set.is_exhaustible:
            taken.add(p.id)
        return p

    for rule in sorted(gacha_set.pity_rules or [], key=lambda r: r.get("index", 0)):
        kind = rule.get("type")
        qty = max(1, int(rule.get("quantity") or 1))
        if kind == "per_draw":
            n = rule.get("draw_count") or rule.get("n")
            need = rule.get("minimum_count")
            if need is None:
                need = qty
            tags = set(rule.get("tag_ids") or [])
            pids = set(rule.get("prize_ids") or [])
            # 配ポスの無料分も連数に入れるかはルールごとに配信者が選ぶ（既定は入れない）
            drawn = paid_count + (free_count if rule.get("include_haipos") else 0)
            if not n or drawn < n or not (tags or pids):
                continue

            def ok(r):
                return (r.get("tag") or {}).get("id") in tags or r.get("prize_id") in pids

            # 数える回は前から drawn 個（前の確定枠で置き換えた回も入れ、その景品も数える。端末の draw.ts と同じ、#603・#611）。
            # 配ポスの無料分は有料分の後ろに並ぶので、配ポスを連数に入れない確定枠は配ポスの回を置き換えない
            window = range(min(drawn, len(results)))
            have = sum(1 for i in window if ok(results[i]))
            for i in reversed(window):
                if have >= need:
                    break
                if ok(results[i]) or results[i].get("is_pity"):
                    continue  # 前の確定枠で入れた景品は置き換えない（#603）
                p = take(rule)
                if p is None:
                    break
                have += 1
                yield rule, (i, p)
        elif kind in ("every_n", "total_count", "total_pt"):
            if kind == "every_n":
                n = rule.get("every_n") or rule.get("n")
                times = (cum_after // n - cum_before // n) if n else 0
            elif kind == "total_count":
                n = rule.get("total_count") or rule.get("n")
                times = 1 if n and cum_before < n <= cum_after else 0
            else:
                n = rule.get("n")
                times = 1 if n and pt_before < n <= pt_after else 0
            if rule.get("reward") == "choice":
                # 好きな物と交換: 景品は配信者があとで選ぶ（呼び出し側で pending の grant にする）
                for _ in range(times * qty):
                    yield rule, ("choice", None)
                continue
            for _ in range(times * qty):
                p = take(rule)
                if p is None:
                    break
                yield rule, (None, p)


def _drawable_prizes(gacha_set: GachaSet, tags_dict: dict, prizes: List[GachaPrize]) -> List[GachaPrize]:
    """ふだんの抽選で出せる景品（重みのガチャは重み > 0、確率のガチャは確率 > 0、#443）。"""
    if not prizes:
        return []
    if getattr(gacha_set.probability_mode, "value", gacha_set.probability_mode) == "weight":
        return [p for p in prizes if (p.weight or 0) > 0]
    probs = calculate_prize_probabilities(gacha_set, list(gacha_set.prizes), tags_dict, [p.id for p in prizes])
    return [p for p in prizes if probs.get(p.id, 0) > 0]


async def roll_gacha(
    db: AsyncSession,
    gacha_set_id: int,
    target_id: int,
    count: int,
    is_test: bool = False,
    is_free_draw: bool = False,
    haipos: bool = False,
    pt_spent: int = 0,
    create_draw: bool = False,
    comp: bool = False,
    pt_on_first_roll: bool = False,
    draw_kind: str = "normal",
    pt_leftover: Optional[int] = None,
    test_name: Optional[str] = None,
) -> dict:
    """
    Roll gacha for a target.

    is_test で target_id が None なら、まだいないリスナー（test_name）として試しに引く（D16。何も作らない・書かない）。

    Supports three draw modes:
    - repeatable: Normal gacha, prizes can repeat
    - exhaustible_set: Draw without replacement across the whole set
    - exhaustible_target: Draw without replacement per target

    Supports two probability modes:
    - weight: Relative probability based on weight values
    - fixed: Absolute probability based on tag probability and individual fixed probabilities

    If is_test=True, does NOT save to DB (no rolls, no distribution).
    Returns remaining_rolls for exhaustible mode.
    """
    gacha_set = await get_gacha_set_by_id(db, gacha_set_id)

    if not gacha_set:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="ガチャセットが見つかりません"
        )

    # テストで引くのは何も書かないので、下書きのままでも引ける（公開にしない, #449）
    runnable = gacha_set.status == GachaSetStatus.ACTIVE.value or (
        is_test and gacha_set.status == GachaSetStatus.DRAFT.value
    )
    if not runnable:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="有効化されたガチャセットのみ実行できます"
        )

    if not gacha_set.prizes:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="ガチャセットに景品が登録されていません"
        )

    free_roll_count = gacha_set.free_roll_count if haipos else 0
    if haipos and free_roll_count <= 0:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="このガチャセットではビラ配布の無料ガチャを使用できません"
        )

    total_count = 0 if comp else count + free_roll_count

    # Advisory lock: serialize concurrent rolls on the same gacha set
    # Uses pg_advisory_xact_lock which auto-releases on commit/rollback
    # Only works on PostgreSQL; skip for SQLite (test environment)
    if not is_test:
        try:
            await db.execute(
                text("SELECT pg_advisory_xact_lock(:ns, :id)"),
                {"ns": 1, "id": gacha_set_id},
            )
        except Exception:
            pass  # SQLite or unsupported driver — skip advisory lock

    # Get target
    if target_id is None and is_test:
        # まだいない人の試し: 持っている物・天井の累計は 0 として引く（target_id IS NULL の行は無い）
        target = Target(name=(test_name or "").strip() or "試し", project_id=gacha_set.project_id, is_archived=False)
    else:
        target = await db.get(Target, target_id)
    if not target or target.project_id != gacha_set.project_id:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="指定された対象者が見つかりません"
        )

    if target.is_archived:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="アーカイブされた対象者にはガチャを実行できません"
        )

    # この引きが作る配ポスの使用・天井の権利。引きの記録ができたら draw_id を付ける（取り消しで外す、#445）
    linked_rows: list = []
    bonus_use = None
    # 配ポスの無料分は 1 人 1 回（#120）。本番の引きと同じトランザクションで記録する（試しは記録しない）
    if haipos and not is_test and target.id is not None:
        used = await db.scalar(select(DistributionBonusUse.id).where(
            DistributionBonusUse.gacha_set_id == gacha_set_id,
            DistributionBonusUse.target_id == target.id,
        ))
        if used or (await roll_store.tally(db, gacha_set_id, target.id)).haipos_used:  # 取り込みの開始値で使った人も（#228）
            raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="この人は配ポス特典をもう使っています")
        bonus_use = DistributionBonusUse(gacha_set_id=gacha_set_id, target_id=target.id)
        linked_rows.append(bonus_use)
        db.add(bonus_use)
        try:
            await db.flush()
        except IntegrityError:
            await db.rollback()
            raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="この人は配ポス特典をもう使っています")

    # Load tags for probability calculation
    tags_dict = await _load_tags_for_set(db, gacha_set)

    # Validate fixed probability mode before rolling
    if gacha_set.is_fixed_probability:
        validation = validate_gacha_set_probability(gacha_set, list(gacha_set.prizes), tags_dict)
        if not validation.is_valid:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="固定確率モードの設定が不正です: " + "; ".join(validation.errors)
            )

    locked_stock_files = await _load_stock_files_for_roll(db, gacha_set, is_test=is_test)
    remaining_stock_by_file_id = {
        file_id: file.stock_quantity
        for file_id, file in locked_stock_files.items()
    }

    def _has_available_stock(prize: GachaPrize) -> bool:
        if prize.is_lose or prize.file_id is None:
            return True
        if prize.file_id not in locked_stock_files:
            return False
        remaining_stock = remaining_stock_by_file_id.get(prize.file_id)
        return remaining_stock is None or remaining_stock > 0

    def _return_swapped_out(prize_id: int, idx: int) -> None:
        """確定枠で置き換えられて渡さなかった景品の在庫を戻し、引切なら出た景品からも外す（#509）。
        この回のほかの結果に同じ物（ファイル、無ければ景品）が無ければ「今回持った物」からも外す（#536、draw.ts と同じ）。"""
        prize = next((p for p in gacha_set.prizes if p.id == prize_id), None)
        if prize is None:
            return
        if not prize.is_lose and prize.file_id is not None and remaining_stock_by_file_id.get(prize.file_id) is not None:
            remaining_stock_by_file_id[prize.file_id] += 1
        if gacha_set.is_exhaustible:
            won_prize_ids.discard(prize_id)
        if prize.is_lose:
            return
        if prize.file_id:
            if not any(j != idx and not r["is_lose"] and r["file_id"] == prize.file_id for j, r in enumerate(results)):
                new_file_ids_this_session.discard(prize.file_id)
        elif not any(j != idx and r["prize_id"] == prize_id for j, r in enumerate(results)):
            new_prize_ids_this_session.discard(prize_id)

    def _consume_stock(prize: GachaPrize) -> None:
        if prize.is_lose or prize.file_id is None:
            return
        if prize.file_id not in remaining_stock_by_file_id:
            return
        remaining_stock = remaining_stock_by_file_id[prize.file_id]
        if remaining_stock is None:
            return
        remaining_stock_by_file_id[prize.file_id] = max(0, remaining_stock - 1)

    def _collect_pity_prizes(
        target_won_files: set[int],
        require_stock: bool = True,
    ) -> List[GachaPrize]:
        """残り全部確定で渡す景品。持っている物はファイルか景品の id で見分け、ファイルの無い当たりも渡す。
        引切はガチャの中で重ならないよう、もう出た景品（won_prize_ids、引切全体は他の人の分も）を外す（#491、draw.ts と同じ）。"""
        pity_prizes: List[GachaPrize] = []
        seen_file_ids = set(target_won_files)
        held_prize_ids = already_owned_prize_ids | new_prize_ids_this_session | won_prize_ids
        for prize in gacha_set.prizes:
            if prize.is_lose or prize.id in held_prize_ids:
                continue
            if prize.file_id and prize.file_id in seen_file_ids:
                continue
            if require_stock and not _has_available_stock(prize):
                continue
            pity_prizes.append(prize)
            if prize.file_id:
                seen_file_ids.add(prize.file_id)
        return pity_prizes

    def _mark_pity_held(prize: GachaPrize) -> None:
        """天井で渡した景品を「持っている」に入れる（ファイルの無い物は景品の id、引切は出た景品にも）。"""
        if prize.file_id:
            new_file_ids_this_session.add(prize.file_id)
        else:
            new_prize_ids_this_session.add(prize.id)
        if gacha_set.is_exhaustible:
            won_prize_ids.add(prize.id)

    def _get_stock_out_prize_names() -> List[str]:
        stock_out_prize_names: List[str] = []
        seen_names = set()
        for prize in gacha_set.prizes:
            if prize.is_lose or prize.file_id is None:
                continue
            if _has_available_stock(prize):
                continue
            if prize.name in seen_names:
                continue
            stock_out_prize_names.append(prize.name)
            seen_names.add(prize.name)
        return stock_out_prize_names

    def _are_all_winning_prizes_out_of_stock() -> bool:
        winning_prize_file_ids = {
            prize.file_id
            for prize in gacha_set.prizes
            if not prize.is_lose and prize.file_id is not None and prize.file_id in locked_stock_files
        }
        if not winning_prize_file_ids:
            return False

        # 無限在庫の当たり景品がある場合は「全在庫切れ」ではない。
        if any(remaining_stock_by_file_id.get(file_id) is None for file_id in winning_prize_file_ids):
            return False

        return all((remaining_stock_by_file_id.get(file_id) or 0) <= 0 for file_id in winning_prize_file_ids)

    # 古い形（gacha_rolls）と新しい形（gacha_draws の seq＋items）を同じに数える（roll_store.lines）
    _mine = (lambda L: L.c.gacha_set_id == gacha_set_id, lambda L: L.c.target_id == target_id)
    # Get current roll count for target in this set.
    # Completed collection draws are not part of cumulative pity.
    current_count = await roll_store.count_rolls(db, *_mine, cum_only=True)  # 番号の基準（今までどおり）
    # 天井の累計はガチャ設定に応じた回数（既定は有料のみ）
    paid_before = await roll_store.count_paid(db, gacha_set_id, target_id)

    # このガチャで持っている景品・ファイル（記録＋取り込みの開始値、#228）。is_new と残り全部確定（本番・試し）で使う
    already_owned_prize_ids, already_owned_file_ids = await _get_target_owned_pity_identifiers(db, gacha_set_id, target_id)
    L = roll_store.lines()

    current_points = await db.scalar(
        select(func.coalesce(func.sum(GachaPrize.point_value * L.c.n), 0))
        .join(L, L.c.gacha_prize_id == GachaPrize.id)
        .where(
            L.c.gacha_set_id == gacha_set_id,
            L.c.target_id == target_id,
            L.c.is_pity == False,
            L.c.is_free_draw == False,
        )
    ) or 0

    # Helper to build tag dict
    def _tag_dict(prize):
        if prize.tag:
            return {"id": prize.tag.id, "name": prize.tag.name, "color": prize.tag.color, "sort_order": prize.tag.sort_order}
        return None

    if comp:
        if not gacha_set.completion_pt:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail="completion_pt が設定されていないガチャでは comp を指定できません",
            )

        already_won_prize_ids = set()
        if gacha_set.is_exhaustible_set:
            already_won_prize_ids = set(await get_set_drawn_prize_ids(db, gacha_set_id))
        elif gacha_set.is_exhaustible_target:
            already_won_prize_ids = set(
                await get_target_won_prize_ids(db, gacha_set_id, target_id)
            )

        comp_prizes: List[GachaPrize] = []
        seen_prize_ids = set()
        for prize in gacha_set.prizes:
            if prize.is_lose or not prize.comp_eligible or prize.id in seen_prize_ids:  # コンプの対象だけ（#382）
                continue
            if gacha_set.is_exhaustible and prize.id in already_won_prize_ids:
                continue
            if not _has_available_stock(prize):
                continue
            comp_prizes.append(prize)
            seen_prize_ids.add(prize.id)
            _consume_stock(prize)

        comp_results = []
        comp_file_ids = []
        comp_draw_id = None
        comp_rolls: List[dict] = []

        for index, prize in enumerate(comp_prizes):
            if not is_test:
                comp_rolls.append(dict(
                    gacha_prize_id=prize.id,
                    roll_number=current_count + index + 1,
                    is_pity=False,
                    is_free_draw=False,
                    is_comp=True,
                    pt_spent=gacha_set.completion_pt if index == 0 else 0,
                ))

            if prize.file_id is not None:
                is_new = prize.file_id not in already_owned_file_ids
                comp_file_ids.append(prize.file_id)
            else:
                is_new = prize.id not in already_owned_prize_ids

            comp_results.append({
                "roll_number": current_count + index + 1,
                "prize_id": prize.id,
                "prize_name": prize.name,
                "is_lose": False,
                "is_pity": False,
                "is_new": is_new,
                "file_id": prize.file_id,
                "lose_message": None,
                "tag": _tag_dict(prize),
                "prize": {
                    "id": prize.id,
                    "name": prize.name,
                    "is_lose": False,
                    "lose_message": None,
                }
            })

        if not is_test:
            if comp_rolls:
                # 古い形でも kind は入れていなかった（NULL＝累計に数えない）。新しい形は "comp"（数えないのは同じ）
                d = await roll_store.write_draw(db, gacha_set_id=gacha_set_id, target_id=target_id, kind="comp", rolls=comp_rolls)
                comp_draw_id = d.id
                for row in linked_rows:
                    row.draw_id = d.id
            for file_id, remaining_stock in remaining_stock_by_file_id.items():
                file = locked_stock_files[file_id]
                if file.stock_quantity is not None:
                    file.stock_quantity = remaining_stock
            await db.commit()

        remaining_rolls = None
        exhausted = False
        if gacha_set.is_exhaustible:
            remaining_available = _drawable_prizes(gacha_set, tags_dict, [
                p for p in gacha_set.prizes
                if p.id not in seen_prize_ids
                and p.id not in already_won_prize_ids
                and _has_available_stock(p)
            ])
            remaining_rolls = len(remaining_available)
            exhausted = remaining_rolls == 0

        return {
            "target_id": target_id,
            "target_name": target.name,
            "gacha_set_id": gacha_set_id,
            "gacha_set_name": gacha_set.name,
            "draw_mode": gacha_set.draw_mode,
            "total_rolls": len(comp_results),
            "remaining_rolls": remaining_rolls,
            "exhausted": exhausted,
            "is_pity": False,
            # 渡す景品が無いコンプは何も書かないので、pt も使っていない（#612）
            "pt_spent": gacha_set.completion_pt if comp_prizes else 0,
            "draw_id": comp_draw_id,
            "stock_out_prize_names": _get_stock_out_prize_names(),
            "all_prizes_out_of_stock": _are_all_winning_prizes_out_of_stock(),
            "results": comp_results,
            "summary": {
                "total_rolls": len(comp_results),
                "wins": len(comp_results),
                "loses": 0,
                "point_total": current_points + sum(p.point_value for p in comp_prizes),
                "unique_files": len(set(comp_file_ids)),
                "file_ids": list(set(comp_file_ids)),
            },
        }

    # For exhaustible mode: get already drawn prizes based on exhaust scope
    # set で持つ（#166: list の in を 1 連ごとに回すと景品数・履歴に対して重い）
    won_prize_ids: set = set()
    if gacha_set.is_exhaustible_set:
        won_prize_ids = set(await get_set_drawn_prize_ids(db, gacha_set_id))
    elif gacha_set.is_exhaustible_target:
        won_prize_ids = set(await get_target_won_prize_ids(db, gacha_set_id, target_id))

    # Get available prizes for exhaustible mode
    available_prizes = [
        p for p in gacha_set.prizes
        if p.id not in won_prize_ids and _has_available_stock(p)
    ]
    # ふだんの抽選で出せる景品。重み 0・確率 0% は天井で名指ししたときだけ出る（#443）
    drawable_prizes = _drawable_prizes(gacha_set, tags_dict, available_prizes)

    # Check pity (天井)
    # 残り全部確定は累計が初めて n を越えた 1 回だけ（#124-1、端末の draw.ts と同じ）。ここは引ける数で見る。
    # 「無料の回も含める」ガチャでは今回の配ポスの無料分も数える。引切は出せる景品の数まで。届かないのに 400 を飛ばすと、pt を取って少なく渡す
    pity_triggered = False
    counts_free = bool(gacha_set.pity_counts_free)
    if gacha_set.pity_enabled and gacha_set.pity_count:
        paid_planned = total_count if counts_free else (0 if is_free_draw else count)
        if gacha_set.is_exhaustible:
            paid_planned = min(paid_planned, len(drawable_prizes))
        if paid_before < gacha_set.pity_count <= paid_before + paid_planned:
            pity_triggered = True

    point_ceiling_triggered = False

    # 引切の残りの回数は出せる景品の数（重み 0・確率 0% を数えると、回数が減っても pt を満額取る、#443）
    if gacha_set.is_exhaustible and not pity_triggered and total_count > len(drawable_prizes):
        scope_label = "セット" if gacha_set.is_exhaustible_set else "対象者"
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"引切型（{scope_label}ベース）の残り抽選可能回数は {len(drawable_prizes)} 回です"
        )

    # For exhaustible mode: check if exhausted
    if gacha_set.is_exhaustible and not drawable_prizes and not pity_triggered:
        return {
            "target_id": target_id,
            "target_name": target.name,
            "gacha_set_id": gacha_set_id,
            "gacha_set_name": gacha_set.name,
            "draw_mode": gacha_set.draw_mode,
            "total_rolls": 0,
            "remaining_rolls": 0,
            "exhausted": True,
            "is_pity": False,
            "stock_out_prize_names": _get_stock_out_prize_names(),
            "all_prizes_out_of_stock": _are_all_winning_prizes_out_of_stock(),
            "pt_spent": 0,
            "results": [],
            "summary": {
                "total_rolls": 0,
                "wins": 0,
                "loses": 0,
                "unique_files": 0,
                "file_ids": []
            }
        }

    # Roll!
    results = []
    won_files = []
    lose_count = 0
    actual_rolls = 0
    request_points = 0
    new_file_ids_this_session = set()  # Track files won in this roll session
    new_prize_ids_this_session = set()  # Track file-less prizes won in this roll session
    draw_id = None
    paid_drawn = 0  # 今回引いた有料の 1 回の数（配ポス・無料分を除く）

    # 1 回の引きは最後に 1 行（gacha_draws の seq＋景品ごとの個数）で書く（2026-11-22）。天井の入れ替え・おまけは書く前に roll_objs を直す
    roll_objs: List[Optional[dict]] = []
    # まとめて引く（2026-11-22 軽量化）: 出せる景品と確率は、変わりうる時だけ作り直す。
    # 変わるのは (a) 引切型で 1 つ引くたび (b) 在庫のある景品の在庫が尽きた時。
    # だから引切型は 1 連ずつ、在庫のある景品があれば「一番少ない残りの在庫」の数まで、無ければ残り全部を 1 回でまとめて引く。
    # この区間の中では出せる景品が変わらないので、1 連ずつ引いた時と分布は同じ。
    weight_mode = getattr(gacha_set.probability_mode, "value", gacha_set.probability_mode) == "weight"
    exhaustible = gacha_set.is_exhaustible
    all_prizes = list(gacha_set.prizes)
    info = {}
    for p in all_prizes:
        info[p.id] = (p.is_lose, p.file_id, p.name, p.point_value or 0, p.lose_message, _tag_dict(p))
    i = 0
    while i < total_count:
        if exhaustible:
            current_available = [p for p in all_prizes if p.id not in won_prize_ids and _has_available_stock(p)]
        else:
            current_available = [p for p in all_prizes if _has_available_stock(p)]
        if not current_available:
            break
        if weight_mode:
            # 重み 0 はふだんの抽選には出ない（天井で名指ししたときだけ）
            current_available = [p for p in current_available if (p.weight or 0) > 0]
            if not current_available:
                break

        probabilities = calculate_prize_probabilities(
            gacha_set, all_prizes, tags_dict, [p.id for p in current_available]
        )
        if not weight_mode:
            # 確率 0% もふだんの抽選には出ない。全部 0 の時に最後の景品に落とさない（#443）
            current_available = [p for p in current_available if probabilities.get(p.id, 0) > 0]
            if not current_available:
                break
        n = total_count - i
        if exhaustible:
            n = 1
        else:
            finite = [
                remaining_stock_by_file_id[p.file_id]
                for p in current_available
                if not p.is_lose and p.file_id is not None
                and remaining_stock_by_file_id.get(p.file_id) is not None
            ]
            if finite:
                n = min(n, min(finite))
        picks = weighted_random_select_many(current_available, probabilities, n)

        for k_, selected_prize in enumerate(picks):
            if k_ and k_ % _YIELD_EVERY == 0:
                await _yield_loop()  # 大きな連数でもイベントループを止めない（#165）
            roll_number = current_count + i + 1
            current_roll_is_free = is_free_draw or i >= count
            sid_ = selected_prize.id
            is_lose, file_id, name, point_value, lose_message, tag = info[sid_]
            if not current_roll_is_free:
                request_points += point_value
                paid_drawn += 1

            # Record roll (skip if test mode)
            if not is_test:
                roll_objs.append(dict(
                    gacha_set_id=gacha_set_id,
                    target_id=target_id,
                    gacha_prize_id=sid_,
                    roll_number=roll_number,
                    is_pity=False,
                    is_free_draw=current_roll_is_free,
                    is_comp=False,
                    pt_spent=(
                        (pt_spent if i == 0 and not current_roll_is_free else 0)
                        if pt_on_first_roll
                        else (1 if pt_spent and not current_roll_is_free else 0)
                    ),
                ))

            if exhaustible:
                won_prize_ids.add(sid_)

            # Determine if this is a new prize for the target
            is_new = True
            if is_lose:
                is_new = False
            elif file_id:
                if file_id in already_owned_file_ids or file_id in new_file_ids_this_session:
                    is_new = False
                else:
                    new_file_ids_this_session.add(file_id)
            else:
                # file_id が None の非ロス景品は prize_id で判定
                if sid_ in already_owned_prize_ids or sid_ in new_prize_ids_this_session:
                    is_new = False
                else:
                    new_prize_ids_this_session.add(sid_)

            results.append({
                "roll_number": roll_number,
                "prize_id": sid_,
                "prize_name": name,
                "is_lose": is_lose,
                "is_pity": False,
                "is_new": is_new,
                "file_id": file_id if not is_lose else None,
                "lose_message": lose_message if is_lose else None,
                "tag": tag,
                "prize": {"id": sid_, "name": name, "is_lose": is_lose, "lose_message": lose_message},
            })
            if is_test:
                roll_objs.append(None)
            actual_rolls += 1

            if is_lose:
                lose_count += 1
            elif file_id:
                won_files.append(file_id)
            _consume_stock(selected_prize)
            i += 1

    # 頼んだより少なく引けた時は、引けた数を返す。有料分が前、配ポスは後ろに並ぶ（端末の draw.ts と同じ、#537）
    drawn_paid_rolls = min(count, i)
    drawn_haipos_rolls = i - drawn_paid_rolls
    # 「無料で引く」回（is_free_draw）は有料の 1 回が無い。天井と応答の paid_rolls は 0 で数える（#575）
    pity_paid_rolls = 0 if is_free_draw else drawn_paid_rolls
    drawn_for_pity = i if counts_free else paid_drawn  # 天井の累計に足す今回の分（記録に書く行と同じ数え方）
    if bonus_use is not None and drawn_haipos_rolls == 0:
        # 配ポスの無料分を 1 回も引けなかった時は、配ポスを使った扱いにしない
        linked_rows.remove(bonus_use)
        await db.delete(bonus_use)
        await db.flush()

    # 引切・在庫切れで頼んだ有料の回数を引けなかった時は、引けた回数で pt と余りを計算し直す（端末の draw.ts と同じ、#489）
    if pt_on_first_roll and pt_spent and paid_drawn < (0 if is_free_draw else count):
        drawn_pt = cost_for_rolls(paid_drawn, gacha_set.pt_per_roll, effective_bundles(gacha_set))
        if pt_leftover is not None:
            pt_leftover += pt_spent - drawn_pt
        pt_spent = drawn_pt
        first_paid = next((o for o in roll_objs if o is not None and not o["is_free_draw"]), None)
        if first_paid is not None:
            first_paid["pt_spent"] = pt_spent

    choice_count = 0  # 好きな物と交換の天井で、今回できた件数
    # 天井の決まり（pity_rules: per_draw・every_n・total_count・total_pt）
    if gacha_set.pity_enabled and gacha_set.pity_rules and actual_rolls > 0:
        # 今回の分はまだ書いていないので、DB の数はそのまま「前の分」
        cum_pt_before = 0
        if any(r.get("type") == "total_pt" for r in gacha_set.pity_rules):
            cum_pt_before = await roll_store.pity_pt(db, gacha_set_id, target_id)  # コンプの pt は数えない（#560）
        # 累計の連数はガチャ設定どおり（既定は有料の 1 回。「無料の回も含める」なら今回の配ポスの無料分も足す）
        bonus_number = current_count + actual_rolls
        for rule, roll_item in apply_pity_rules(
            gacha_set=gacha_set,
            results=results,
            paid_count=pity_paid_rolls,  # 「◯連で確定」は実際に引けた有料の回数で見る（端末の draw.ts と同じ、#602。無料で引く回は 0、#575）
            cum_before=paid_before,
            cum_after=paid_before + drawn_for_pity,
            pt_before=cum_pt_before,
            pt_after=cum_pt_before + (0 if is_free_draw else (pt_spent or 0)),  # 無料で引く回は払った pt が 0（#575）
            won_prize_ids=set(won_prize_ids) if gacha_set.is_exhaustible else set(),
            has_stock=_has_available_stock,
            free_count=drawn_haipos_rolls,
        ):
            idx, prize = roll_item
            if idx == "choice":
                choice_count += 1
                continue
            if idx is not None:
                old = results[idx]
                if old["is_lose"]:
                    lose_count -= 1
                elif old.get("file_id") in won_files:
                    won_files.remove(old["file_id"])
                _return_swapped_out(old["prize_id"], idx)
                if roll_objs and roll_objs[idx] is not None:
                    roll_objs[idx]["gacha_prize_id"] = prize.id
                    roll_objs[idx]["is_pity"] = True
                    roll_objs[idx]["is_swap"] = not roll_objs[idx]["is_free_draw"]  # 有料の 1 回のまま（#124-5）
                roll_number = old["roll_number"]
            else:
                bonus_number += 1
                roll_number = bonus_number
                if not is_test:
                    roll_objs.append(dict(
                        gacha_prize_id=prize.id, roll_number=roll_number, is_pity=True,
                        is_free_draw=False, is_comp=False, pt_spent=0,
                    ))
                actual_rolls += 1
            is_new = bool(prize.file_id) and prize.file_id not in already_owned_file_ids and prize.file_id not in new_file_ids_this_session
            _mark_pity_held(prize)  # ファイルの無い物も持っているに入れ、同じ回の残り全部確定で重ねない（#558）
            item = {
                "roll_number": roll_number, "prize_id": prize.id, "prize_name": prize.name,
                "is_lose": prize.is_lose, "is_pity": True, "is_new": is_new,
                "file_id": prize.file_id if not prize.is_lose else None,
                "lose_message": prize.lose_message if prize.is_lose else None,
                "tag": _tag_dict(prize), "pity_rule_index": rule.get("index"),
                "prize": {"id": prize.id, "name": prize.name, "is_lose": prize.is_lose, "lose_message": prize.lose_message},
            }
            if idx is not None:
                results[idx] = item
            else:
                results.append(item)
            if prize.is_lose:
                lose_count += 1
            elif prize.file_id:
                won_files.append(prize.file_id)
            _consume_stock(prize)

    if gacha_set.pity_enabled and gacha_set.pity_count:
        # 引けた数で決め直す（在庫が尽きて頼んだより少なかったとき）
        pity_triggered = paid_before < gacha_set.pity_count <= paid_before + drawn_for_pity
    if gacha_set.point_ceiling_enabled and gacha_set.point_ceiling_count:
        if current_points + request_points >= gacha_set.point_ceiling_count:
            point_ceiling_triggered = True

    if not any(not p.is_lose for p in gacha_set.prizes):
        choice_count = 0  # 当たりが 1 つも無いガチャでは選べる物が無いので、交換の権利は出来ない（#572）
    pity_pending = 0
    if is_test:
        pity_pending = choice_count
    elif any(r.get("reward") == "choice" for r in (gacha_set.pity_rules or [])):
        for _ in range(choice_count):
            linked_rows.append(await create_choice_pity_grant(db, gacha_set, target_id))
        # 応答は「このリスナーの交換待ちの合計」（前の分も含む）
        pity_pending = await count_pending_choice_pity_grants(db, gacha_set_id, target_id)

    # Handle pity (天井): give all remaining un-won non-lose prizes
    pity_triggered = pity_triggered or point_ceiling_triggered
    if pity_triggered and not is_test:
        target_won_files = set(already_owned_file_ids)  # 今回の分はまだ書いていない
        # Also include files won in this session
        target_won_files.update(new_file_ids_this_session)

        # Find un-won non-lose prizes in this set with stock remaining
        unwon_prizes = _collect_pity_prizes(
            target_won_files,
            require_stock=False,
        )
        deferred_prizes = [
            prize for prize in unwon_prizes
            if not _has_available_stock(prize)
        ]
        if deferred_prizes:
            linked_rows.extend(await defer_pity_prizes(
                db=db,
                gacha_set_id=gacha_set_id,
                target_id=target_id,
                prizes=deferred_prizes,
            ))
        unwon_prizes = [
            prize for prize in unwon_prizes
            if _has_available_stock(prize)
        ]

        pity_roll_number = current_count + actual_rolls + 1
        for prize in unwon_prizes:
            roll_objs.append(dict(
                gacha_prize_id=prize.id, roll_number=pity_roll_number, is_pity=True,
                is_free_draw=False, is_comp=False, pt_spent=0,
            ))

            is_new = prize.file_id not in already_owned_file_ids and prize.file_id not in new_file_ids_this_session
            _mark_pity_held(prize)

            result = {
                "roll_number": pity_roll_number,
                "prize_id": prize.id,
                "prize_name": prize.name,
                "is_lose": False,
                "is_pity": True,
                "is_new": is_new,
                "file_id": prize.file_id,
                "lose_message": None,
                "tag": _tag_dict(prize),
                "prize": {
                    "id": prize.id,
                    "name": prize.name,
                    "is_lose": False,
                    "lose_message": None,
                }
            }
            results.append(result)
            if prize.file_id:
                won_files.append(prize.file_id)
            _consume_stock(prize)
            pity_roll_number += 1
            actual_rolls += 1
    elif pity_triggered and is_test:
        # Test mode pity: simulate giving un-won prizes
        target_won_files = set(already_owned_file_ids)
        target_won_files.update(new_file_ids_this_session)
        unwon_prizes = _collect_pity_prizes(target_won_files)
        pity_roll_number = current_count + actual_rolls + 1
        for prize in unwon_prizes:
            is_new = prize.file_id not in already_owned_file_ids and prize.file_id not in new_file_ids_this_session
            _mark_pity_held(prize)
            result = {
                "roll_number": pity_roll_number,
                "prize_id": prize.id,
                "prize_name": prize.name,
                "is_lose": False,
                "is_pity": True,
                "is_new": is_new,
                "file_id": prize.file_id,
                "lose_message": None,
                "tag": _tag_dict(prize),
                "prize": {
                    "id": prize.id,
                    "name": prize.name,
                    "is_lose": False,
                    "lose_message": None,
                }
            }
            results.append(result)
            if prize.file_id:
                won_files.append(prize.file_id)
            _consume_stock(prize)
            pity_roll_number += 1
            actual_rolls += 1

    # 天井の置き換えで中身が変わるので、is_new は確定した並びで付け直す（同じファイルの置き換え・ファイルの無い天井の景品）
    held = already_owned_file_ids | {f"p{i}" for i in already_owned_prize_ids}
    for r in results:
        key = r["file_id"] or f"p{r['prize_id']}"
        r["is_new"] = not r["is_lose"] and key not in held
        held.add(key)

    if not is_test:
        if roll_objs:
            # 古い形で create_draw=False（"legacy" の pt の口）は引きの行が無く、累計に数えていた。kind を入れた引きも数えるので同じ
            d = await roll_store.write_draw(db, gacha_set_id=gacha_set_id, target_id=target_id, kind=draw_kind, rolls=roll_objs)
            draw_id = d.id if create_draw else None
            for row in linked_rows:
                row.draw_id = d.id
        for file_id, remaining_stock in remaining_stock_by_file_id.items():
            file = locked_stock_files[file_id]
            if file.stock_quantity is not None:
                file.stock_quantity = remaining_stock
        await db.commit()

    # Calculate remaining rolls for exhaustible mode
    remaining_rolls = None
    exhausted = False
    if gacha_set.is_exhaustible:
        remaining_available = _drawable_prizes(gacha_set, tags_dict, [
            p for p in gacha_set.prizes
            if p.id not in won_prize_ids and _has_available_stock(p)
        ])
        remaining_rolls = len(remaining_available)
        exhausted = remaining_rolls == 0

    # Build summary
    summary = {
        "total_rolls": actual_rolls,
        "wins": actual_rolls - lose_count,
        "loses": lose_count,
        "point_total": current_points + request_points,
        "unique_files": len(set(won_files)),
        "file_ids": list(set(won_files))
    }

    return {
        "target_id": target_id,
        "target_name": target.name,
        "gacha_set_id": gacha_set_id,
        "gacha_set_name": gacha_set.name,
        "draw_mode": gacha_set.draw_mode,
        "total_rolls": actual_rolls,
        "remaining_rolls": remaining_rolls,
        "exhausted": exhausted,
        "is_pity": pity_triggered,
        "pity_pending": pity_pending,
        "pity_choice_new": choice_count,
        "pt_spent": pt_spent,
        "pt_leftover": pt_leftover,
        "paid_rolls": pity_paid_rolls if not comp else 0,
        "haipos_rolls": drawn_haipos_rolls,
        "draw_id": draw_id,
        "stock_out_prize_names": _get_stock_out_prize_names(),
        "all_prizes_out_of_stock": _are_all_winning_prizes_out_of_stock(),
        "results": results,
        "summary": summary
    }


# 履歴は 1 回に返す行の数に上限を付け、続きは offset で取る（#167）。数（合計・当たり・ハズレ・天井）は SQL で数える。
HISTORY_PAGE = 200
_HISTORY_DRAW_BATCH = 32


def _history_kind(kind: str):
    if kind == "win":
        return GachaPrize.is_lose == False  # noqa: E712
    if kind == "lose":
        return GachaPrize.is_lose == True  # noqa: E712
    if kind == "pity":
        return GachaRoll.is_pity == True  # noqa: E712
    return None


def _history_keep(kind: str, is_lose: bool, is_pity: bool) -> bool:
    if kind == "win":
        return not is_lose
    if kind == "lose":
        return bool(is_lose)
    if kind == "pity":
        return bool(is_pity)
    return True


async def history_rolls_page(
    db: AsyncSession, target_id: int, gacha_set_id: int, kind: str = "all",
    offset: int = 0, limit: int = HISTORY_PAGE, with_file: bool = False,
) -> tuple:
    """その人のそのガチャの引いた行を何連目かの順に limit 行。続きがあれば次の offset、無ければ None。
    古い形（gacha_rolls）と新しい形（gacha_draws の seq）を何連目かの順に合わせる。"""
    need = offset + limit + 1
    cols = [GachaRoll.roll_number, GachaRoll.id, GachaPrize.name, GachaPrize.is_lose, GachaRoll.is_pity, GachaRoll.rolled_at, GachaPrize.file_id, GachaPrize.id]
    q = (
        select(*cols)
        .join(GachaPrize, GachaRoll.gacha_prize_id == GachaPrize.id)
        .where(GachaRoll.target_id == target_id, GachaRoll.gacha_set_id == gacha_set_id, GachaRoll.voided_at.is_(None))
    )
    cond = _history_kind(kind)
    if cond is not None:
        q = q.where(cond)
    # その人が受け取るファイル（割当があれば割当、#383）
    from app.services import prize_override
    own = {pid: f.id for pid, f in (await prize_override.files_of(db, target_id)).items()} if with_file else {}
    rows = [((rn, 0, rid, 0), name, is_lose, is_pity, at, own.get(pid, fid))
            for rn, rid, name, is_lose, is_pity, at, fid, pid in (await db.execute(q.order_by(GachaRoll.roll_number, GachaRoll.id).limit(need))).all()]
    draw_meta_q = select(GachaDraw.id, GachaDraw.first_roll, GachaDraw.roll_count).where(
        GachaDraw.gacha_set_id == gacha_set_id,
        GachaDraw.target_id == target_id,
        GachaDraw.seq.isnot(None),
        GachaDraw.voided_at.is_(None),
    )
    if kind in ("win", "lose", "pity"):
        item_q = select(GachaDrawItem.id).where(
            GachaDrawItem.draw_id == GachaDraw.id,
            GachaDrawItem.count > 0,
        )
        if kind == "pity":
            item_q = item_q.where(GachaDrawItem.is_pity == True)  # noqa: E712
        else:
            item_q = item_q.join(GachaPrize, GachaDrawItem.gacha_prize_id == GachaPrize.id).where(
                GachaPrize.is_lose == (kind == "lose")
            )
        draw_meta_q = draw_meta_q.where(item_q.exists())
    draw_meta = (
        await db.execute(
            draw_meta_q.order_by(func.coalesce(GachaDraw.first_roll, 1), GachaDraw.id)
        )
    ).all()
    if draw_meta:
        prizes: Dict[int, GachaPrize] = {}

        def _iter_draw_rows(d: GachaDraw):
            for r in roll_store.iter_expand(d):
                pz = prizes.get(r.gacha_prize_id)
                is_lose = bool(pz.is_lose) if pz else False
                if not _history_keep(kind, is_lose, r.is_pity):
                    continue
                yield (
                    (r.roll_number, 1, d.id, r.draw_index),
                    pz.name if pz else None,
                    is_lose,
                    r.is_pity,
                    r.rolled_at,
                    own.get(pz.id, pz.file_id) if pz else None,
                )

        pos = 0
        total_draws = len(draw_meta)
        while pos < total_draws:
            if len(rows) >= need and (draw_meta[pos][1] or 1) > rows[need - 1][0][0]:
                break
            batch_ids: List[int] = []
            if len(rows) >= need:
                cutoff = rows[need - 1][0][0]
                while pos < total_draws and len(batch_ids) < _HISTORY_DRAW_BATCH and (draw_meta[pos][1] or 1) <= cutoff:
                    batch_ids.append(draw_meta[pos][0])
                    pos += 1
            else:
                remaining = need - len(rows)
                cum_rolls = 0
                while pos < total_draws and len(batch_ids) < _HISTORY_DRAW_BATCH:
                    did, _, rc = draw_meta[pos]
                    batch_ids.append(did)
                    pos += 1
                    cum_rolls += max(rc or 0, 0)
                    if cum_rolls >= remaining:
                        break
            if not batch_ids:
                break
            draws_by_id = {
                d.id: d
                for d in (await db.scalars(select(GachaDraw).where(GachaDraw.id.in_(batch_ids)))).all()
            }
            batch_draws = [draws_by_id[did] for did in batch_ids if did in draws_by_id]
            new_pids = {
                pid
                for d in batch_draws
                for pid in ((d.seq or {}).get("p") or [])
                if pid not in prizes
            }
            if new_pids:
                for p in (await db.scalars(select(GachaPrize).where(GachaPrize.id.in_(new_pids)))).all():
                    prizes[p.id] = p
            rows = list(
                itertools.islice(
                    heapq.merge(rows, *(_iter_draw_rows(d) for d in batch_draws), key=lambda x: x[0]),
                    need,
                )
            )
    rows = rows[offset:offset + limit + 1]
    more = len(rows) > limit
    out = []
    for key, name, is_lose, is_pity, rolled_at, file_id in rows[:limit]:
        r = {"roll_number": key[0], "prize_name": name, "is_lose": is_lose}
        if with_file:
            r["file_id"] = file_id if not is_lose else None
        else:
            r["is_pity"] = is_pity
            r["rolled_at"] = rolled_at.isoformat() if rolled_at else None
        out.append(r)
    return out, (offset + limit if more else None)


async def get_target_gacha_summary(
    db: AsyncSession,
    gacha_set_id: int,
    target_id: int,
    offset: int = 0,
    limit: int = HISTORY_PAGE,
) -> dict:
    """Get a target's gacha summary for a set. 数は SQL で数え、rolls は limit 行ずつ（next_offset で続き）。"""
    from sqlalchemy import case
    L = roll_store.lines()
    total, loses, distinct = (await db.execute(
        select(roll_store.total(L), func.coalesce(func.sum(case((GachaPrize.is_lose == True, L.c.n), else_=0)), 0),  # noqa: E712
               func.count(func.distinct(case((GachaPrize.is_lose == False, L.c.gacha_prize_id)))))  # noqa: E712
        .join(GachaPrize, L.c.gacha_prize_id == GachaPrize.id)
        .where(L.c.gacha_set_id == gacha_set_id, L.c.target_id == target_id)
    )).one()
    if not total:
        return {"total_rolls": 0, "wins": 0, "loses": 0, "distinct_prizes": 0, "duplicates": 0,
                "file_ids": [], "rolls": [], "next_offset": None}
    from app.services import prize_override
    fid = prize_override.file_id()  # その人が受け取るファイル（割当があれば割当、#383）
    file_ids = [r[0] for r in (await db.execute(
        prize_override.join(select(fid).select_from(L), L)
        .where(L.c.gacha_set_id == gacha_set_id, L.c.target_id == target_id,
               GachaPrize.is_lose == False, fid.isnot(None))  # noqa: E712
        .distinct()
    )).all()]
    rolls, nxt = await history_rolls_page(db, target_id, gacha_set_id, "all", offset, limit, with_file=True)
    wins = int(total) - int(loses)
    return {"total_rolls": int(total), "wins": wins, "loses": int(loses),
            "distinct_prizes": int(distinct), "duplicates": wins - int(distinct),
            "file_ids": file_ids, "rolls": rolls, "next_offset": nxt}


async def get_all_gacha_history_for_target(
    db: AsyncSession,
    target_id: int,
    limit: int = HISTORY_PAGE,
) -> List[dict]:
    """Get all gacha history for a target across all gacha sets.

    ガチャごとの数は SQL の集計、rolls は最初の limit 行（何連目かの順）。続きは next_offset で
    history_rolls_page から取る（#167）。
    """
    from sqlalchemy import case
    L = roll_store.lines()
    groups = (await db.execute(
        select(
            L.c.gacha_set_id, GachaSet.name, roll_store.total(L),
            func.coalesce(func.sum(case((GachaPrize.is_lose == True, L.c.n), else_=0)), 0),  # noqa: E712
            func.coalesce(func.sum(case((L.c.is_pity == True, L.c.n), else_=0)), 0),  # noqa: E712
            func.count(func.distinct(case((GachaPrize.is_lose == False, L.c.gacha_prize_id)))),  # noqa: E712
        )
        .join(GachaPrize, L.c.gacha_prize_id == GachaPrize.id)
        .outerjoin(GachaSet, L.c.gacha_set_id == GachaSet.id)
        .where(L.c.target_id == target_id)
        .group_by(L.c.gacha_set_id, GachaSet.name)
        .order_by(L.c.gacha_set_id)
    )).all()
    out = []
    for gs_id, name, total, loses, pity, distinct in groups:
        rolls, nxt = await history_rolls_page(db, target_id, gs_id, "all", 0, limit)
        out.append({
            "gacha_set_id": gs_id,
            "gacha_set_name": name if name is not None else "Unknown",
            "total_rolls": int(total),
            "wins": int(total) - int(loses),
            "loses": int(loses),
            "pity_count": int(pity),
            "distinct_prizes": int(distinct),
            "duplicates": int(total) - int(loses) - int(distinct),
            "rolls": rolls,
            "next_offset": nxt,
        })
    return out


async def sync_target_distribution(
    db: AsyncSession,
    target_id: int,
    project_id: int,
    file_ids: List[int],
    gacha_set_id: Optional[int] = None
) -> Distribution:
    """Create or update distribution for a target."""
    result = await db.execute(
        select(Distribution).where(
            Distribution.target_id == target_id,
            Distribution.project_id == project_id
        )
    )
    distribution = result.scalar_one_or_none()

    if not distribution:
        distribution = Distribution(
            project_id=project_id,
            target_id=target_id,
            gacha_set_id=gacha_set_id,
            download_token=secrets.token_urlsafe(48),
            file_ids=file_ids
        )
        db.add(distribution)
    else:
        # Merge file IDs
        existing_ids = set(distribution.file_ids)
        new_ids = set(file_ids)
        distribution.file_ids = list(existing_ids | new_ids)

    await db.commit()
    await db.refresh(distribution)

    return distribution


async def use_distribution_bonus(
    db: AsyncSession,
    project_id: int,
    gacha_set_id: int,
    target_id: int,
) -> None:
    """Use the distribution boss bonus once for each listener and gacha set."""
    gacha_set = await get_gacha_set_by_id(db, gacha_set_id, project_id)
    if not gacha_set:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="ガチャセットが見つかりません",
        )

    target = await db.scalar(
        select(Target).where(
            Target.id == target_id,
            Target.project_id == project_id,
        )
    )
    if not target:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="対象者が見つかりません",
        )

    bonus_use = await db.scalar(
        select(DistributionBonusUse).where(
            DistributionBonusUse.gacha_set_id == gacha_set_id,
            DistributionBonusUse.target_id == target_id,
        )
    )
    if bonus_use or (await roll_store.tally(db, gacha_set_id, target_id)).haipos_used:  # 取り込みの開始値で使った人も（#228）
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="配布ボスボーナスは既に使用済みです",
        )

    db.add(DistributionBonusUse(gacha_set_id=gacha_set_id, target_id=target_id))
    try:
        await db.commit()
    except IntegrityError:
        await db.rollback()
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="配布ボスボーナスは既に使用済みです",
        )
