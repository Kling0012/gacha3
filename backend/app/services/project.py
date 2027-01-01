"""
Project service for project management operations.
Simplified version: Owner-based access control.
"""
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, func, or_, update
from sqlalchemy.orm import selectinload
from typing import Optional, List
from fastapi import HTTPException, status
from pathlib import Path
import hashlib
from datetime import datetime, timedelta, timezone
from app.services import roll_store

from app.models.project import Project, ProjectStatus
from app.models.user import User
from app.models.gacha import (
    DeferredPityGrant,
    GachaSet,
    GachaPrize,
    GachaRoll,
    GachaDraw,
    GachaSetStatus,
    GachaPityGrant,
    GachaTargetTally,
)
from app.models.target import Target
from app.models.file import File
from app.models.distribution import Distribution, DistributionBonusUse
from app.models.prize_tag import PrizeTag
from app.models.receive_link import ViewerReceiveLink
from app.config import settings
from app.schemas.project import LocalImportPayload
from app.schemas.project import LocalProjectImportPayload


async def get_project_by_id(db: AsyncSession, project_id: int) -> Optional[Project]:
    """Get a project by ID."""
    result = await db.execute(
        select(Project).where(Project.id == project_id)
    )
    return result.scalar_one_or_none()


async def get_project_with_counts(db: AsyncSession, project_id: int) -> Optional[dict]:
    """Get a project with target and gacha set counts."""
    project = await get_project_by_id(db, project_id)
    if not project:
        return None

    # Count active targets
    target_count = await db.scalar(
        select(func.count(Target.id)).where(
            Target.project_id == project_id,
            Target.is_archived == False
        )
    )

    # Count gacha sets
    gacha_count = await db.scalar(
        select(func.count(GachaSet.id)).where(
            GachaSet.project_id == project_id
        )
    )

    # 景品ライブラリ（配信者の全部の景品ファイル）の数
    from app.services.file_upload import in_library_of
    file_count = await db.scalar(
        select(func.count(File.id)).where(
            in_library_of(project_id)
        )
    )

    return {
        "project": project,
        "target_count": target_count or 0,
        "gacha_set_count": gacha_count or 0,
        "file_count": file_count or 0,
    }


async def list_public_projects(
    db: AsyncSession,
    page: int = 1,
    page_size: int = 20,
    search: Optional[str] = None
) -> tuple[List[Project], int]:
    """
    List public projects with optional search.

    Returns tuple of (projects, total_count).
    """
    query = select(Project).where(
        Project.status == ProjectStatus.ACTIVE.value,
        Project.allow_search == True,
        Project.is_solo == False,  # 単体のガチャの隠れたイベント（#346 案 A）は出さない
    )

    if search:
        search_term = f"%{search}%"
        query = query.where(
            or_(
                Project.name.ilike(search_term),
                Project.description.ilike(search_term)
            )
        )

    # Count total
    count_query = select(func.count()).select_from(query.subquery())
    total = await db.scalar(count_query) or 0

    # Paginate
    query = query.order_by(Project.created_at.desc())
    query = query.offset((page - 1) * page_size).limit(page_size)

    result = await db.execute(query)
    projects = list(result.scalars().all())

    return projects, total


async def create_project(
    db: AsyncSession,
    name: str,
    owner_user_id: int,
    description: Optional[str] = None,
    is_public: bool = False,
    password: Optional[str] = None,
    allow_search: bool = False
) -> Project:
    """
    Create a new project.

    Args:
        db: Database session
        name: Project name
        owner_user_id: User ID of the project owner
        description: Optional description
        is_public: Whether project is publicly visible
        password: Optional password for access control
        allow_search: Whether to show in search results

    Returns:
        Created project instance
    """
    # Verify owner user exists
    owner_user = await db.get(User, owner_user_id)
    if not owner_user:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="指定されたユーザーが見つかりません"
        )

    # Create project
    project = Project(
        name=name,
        description=description,
        is_public=is_public,
        password=hashlib.sha256(password.encode()).hexdigest() if password else None,
        allow_search=allow_search,
        created_by=owner_user_id,
        status=ProjectStatus.ACTIVE.value
    )

    db.add(project)
    await db.commit()
    await db.refresh(project)

    return project


async def import_local_payload(
    db: AsyncSession,
    user_id: int,
    project_id: int,
    payload: LocalImportPayload,
) -> dict:
    await verify_project_access(db, user_id, project_id)
    await refuse_solo(db, project_id)

    if len(payload.gachas) > settings.IMPORT_MAX_GACHAS:
        raise HTTPException(status_code=422, detail="ガチャ数が上限を超えています")
    if len(payload.listeners) > settings.IMPORT_MAX_LISTENERS:
        raise HTTPException(status_code=422, detail="メンバー数が上限を超えています")

    prizes = [prize for gacha in payload.gachas for prize in gacha.prizes]
    if len(prizes) > settings.IMPORT_MAX_PRIZES:
        raise HTTPException(status_code=422, detail="賞品数が上限を超えています")

    file_ids = {prize.file_id for prize in prizes}
    from app.services.file_upload import in_library_of
    if file_ids:
        files_result = await db.execute(
            select(File.id).where(in_library_of(project_id), File.id.in_(file_ids))
        )
        missing_file_ids = file_ids - set(files_result.scalars().all())
        if missing_file_ids:
            raise HTTPException(status_code=422, detail="存在しないファイル参照があります")

    from app.services.listeners import get_or_add_listener, join_project, project_owner_id
    owner_id = await project_owner_id(db, project_id)
    for listener_data in payload.listeners:
        # 同じ名前の人は共通の名簿の人（2026-11-22）。もうこのイベントの参加者なら参加も増やさない
        lis = await get_or_add_listener(db, owner_id, listener_data.name)
        await join_project(db, project_id, lis)

    for gacha_data in payload.gachas:
        gacha_set = GachaSet(
            project_id=project_id,
            name=gacha_data.name,
            draw_mode=gacha_data.draw_mode,
            probability_mode=gacha_data.probability_mode,
            pity_enabled=gacha_data.pity_enabled,
            pity_count=gacha_data.pity_count,
        )
        db.add(gacha_set)
        await db.flush()
        for prize_data in gacha_data.prizes:
            db.add(
                GachaPrize(
                    gacha_set_id=gacha_set.id,
                    file_id=prize_data.file_id,
                    name=prize_data.name,
                    weight=prize_data.weight,
                    is_lose=prize_data.is_lose,
                )
            )

    await db.commit()
    return {
        "gachas": len(payload.gachas),
        "prizes": len(prizes),
        "listeners": len(payload.listeners),
    }


async def import_local_project(
    db: AsyncSession,
    user_id: int,
    payload: LocalProjectImportPayload,
) -> dict:
    if len(payload.gachas) > settings.IMPORT_MAX_GACHAS:
        raise HTTPException(status_code=422, detail="ガチャ数が上限を超えています")
    if len(payload.listeners) > settings.IMPORT_MAX_LISTENERS:
        raise HTTPException(status_code=422, detail="メンバー数が上限を超えています")

    prizes = [prize for gacha in payload.gachas for prize in gacha.prizes]
    if len(prizes) > settings.IMPORT_MAX_PRIZES:
        raise HTTPException(status_code=422, detail="賞品数が上限を超えています")

    tag_local_ids = {tag.local_id for tag in payload.tags}
    referenced_tag_ids = {
        prize.tag_local_id
        for gacha in payload.gachas
        for prize in gacha.prizes
        if prize.tag_local_id is not None
    }
    unknown_tag_ids = referenced_tag_ids - tag_local_ids
    if unknown_tag_ids:
        raise HTTPException(status_code=422, detail="存在しないタグ参照があります")

    # 天井の決まり・pt・引いた記録の参照を、書く前に全部確かめる（全部か無し）
    from app.schemas.gacha import _validate_pity_rules
    from app.services.gacha_engine import _validate_bundle_settings, _validate_bundles

    prize_local_ids = {p.local_id for g in payload.gachas for p in g.prizes}
    gacha_prize_ids = {g.local_id: {p.local_id for p in g.prizes} for g in payload.gachas}
    listener_local_ids = {l.local_id for l in payload.listeners}
    for gacha in payload.gachas:
        _validate_bundle_settings(gacha.pt_per_roll, gacha.bundle_count, gacha.bundle_price)
        _validate_bundles(gacha.pt_per_roll, gacha.bundles)
        for rule in gacha.pity_rules or []:
            if set(rule.get("tag_local_ids") or []) - tag_local_ids:
                raise HTTPException(status_code=422, detail="天井の決まりに存在しないタグ参照があります")
            if set(rule.get("prize_local_ids") or []) - gacha_prize_ids[gacha.local_id]:
                raise HTTPException(status_code=422, detail="天井の決まりに存在しない景品参照があります")
    for draw in payload.draws:
        if draw.gacha_local_id not in gacha_prize_ids or draw.listener_local_id not in listener_local_ids:
            raise HTTPException(status_code=422, detail="引いた記録に存在しないガチャ・メンバー参照があります")
        for r in draw.results:
            if r.prize_local_id is not None and r.prize_local_id not in gacha_prize_ids[draw.gacha_local_id]:
                raise HTTPException(status_code=422, detail="引いた記録に存在しない景品参照があります")
    for gid, by_listener in (payload.tallies or {}).items():
        if gid not in gacha_prize_ids or set(by_listener) - listener_local_ids:
            raise HTTPException(status_code=422, detail="累計に存在しないガチャ・メンバー参照があります")
        if any(set(t.prizes) - gacha_prize_ids[gid] for t in by_listener.values()):
            raise HTTPException(status_code=422, detail="累計に存在しない景品参照があります")

    project = Project(
        name=payload.project.name,
        description=payload.project.description,
        is_public=payload.project.is_public,
        allow_search=payload.project.allow_search,
        created_by=user_id,
        status=ProjectStatus.ACTIVE.value,
    )
    db.add(project)
    await db.flush()

    # レアリティはガチャごと（2026-11-27）: 端末のレアリティを取り込むガチャそれぞれの物として写す。
    # ガチャが 1 つも無ければ、次に作るガチャの雛形としてイベントに残す
    from app.services.prize_tag import clone_tags_into_set
    tag_seeds = [dict(key=t.local_id, name=t.name, color=t.color, probability=t.probability, sort_order=t.sort_order) for t in payload.tags]
    tag_id_map = {}
    if not payload.gachas:
        for seed in tag_seeds:
            tag = PrizeTag(project_id=project.id, name=seed["name"], color=seed["color"], probability=seed["probability"], sort_order=seed["sort_order"])
            db.add(tag)
            await db.flush()
            tag_id_map[seed["key"]] = tag.id

    # 端末で出した受け取りリンク（#123-4）: 同じ端末の「端末のガチャ」に同じ名前のリスナーがいれば、
    # そのリンク（dl_token）と人を取り込んだリスナーへ移す。配信中に渡したリンクに、取り込んだ後の引きも届く。
    device_targets: dict = {}
    if payload.device_key:
        dev = await db.scalar(select(Project).where(Project.created_by == user_id, Project.local_key == payload.device_key))
        if dev is not None:
            for t in (await db.scalars(select(Target).where(Target.project_id == dev.id, Target.is_archived.is_(False)))).all():
                device_targets.setdefault(t.name, t)

    listener_id_map = {}
    for listener_data in payload.listeners:
        from app.services.listeners import get_or_add_listener, join_project
        old = device_targets.pop(listener_data.name, None)
        if old is not None:
            # 前のリンクの持ち主はアーカイブして別のトークンにし、そのトークンを新しいリスナーに渡す
            token, listener_ref, code = old.dl_token, old.listener_id, old.short_code
            old.rotate_dl_token()  # 短い別名も一緒に新しいリスナーへ移す
            old.is_archived = True
            old.archived_at = datetime.now(timezone.utc)
            old.archived_name = old.name
            await db.flush()
        else:
            # 同じ名前の人は共通の名簿の人（2026-11-22）。同じ取り込みの中の同じ名前は同じ参加にまとまる
            lis = await get_or_add_listener(db, user_id, listener_data.name)
            listener_id_map[listener_data.local_id] = (await join_project(db, project.id, lis)).id
            continue
        listener = Target(
            project_id=project.id,
            name=listener_data.name,
            dl_token=token,
            short_code=code,
            listener_id=listener_ref,
        )
        db.add(listener)
        await db.flush()
        # 視聴者が「自分の景品」に足した行も、リンクと一緒に新しいリスナーへ移す（#580）
        await db.execute(update(ViewerReceiveLink).where(ViewerReceiveLink.target_id == old.id).values(target_id=listener.id))
        listener_id_map[listener_data.local_id] = listener.id

    gacha_id_map = {}
    prize_id_map = {}
    prize_file_map = {}
    file_objs: dict = {}
    choice_placeholder: dict = {}  # 交換待ちの仮の景品（選ぶまでの値、サーバーで回したときと同じ）
    for gacha_data in payload.gachas:
        gacha_set = GachaSet(
            project_id=project.id,
            name=gacha_data.name,
            description=gacha_data.description,
            draw_mode=gacha_data.draw_mode,
            probability_mode=gacha_data.probability_mode,
            pity_enabled=gacha_data.pity_enabled,
            pity_count=gacha_data.pity_count,
            point_ceiling_enabled=gacha_data.point_ceiling_enabled,
            point_ceiling_count=gacha_data.point_ceiling_count,
            pt_per_roll=gacha_data.pt_per_roll,
            bundle_count=gacha_data.bundle_count,
            bundle_price=gacha_data.bundle_price,
            bundles=_validate_bundles(gacha_data.pt_per_roll, gacha_data.bundles),
            completion_pt=gacha_data.completion_pt,
            free_roll_count=gacha_data.free_roll_count or 0,
            # 景品 0 個のガチャは回せないので下書きで取り込む（#123-6）
            status=(GachaSetStatus.ACTIVE.value if gacha_data.activate and gacha_data.prizes else GachaSetStatus.DRAFT.value),
        )
        db.add(gacha_set)
        await db.flush()
        gacha_id_map[gacha_data.local_id] = gacha_set.id
        set_tag_map = await clone_tags_into_set(db, project.id, gacha_set.id, tag_seeds)
        for k, v in set_tag_map.items():
            tag_id_map.setdefault(k, v)

        for prize_data in gacha_data.prizes:
            prize = GachaPrize(
                gacha_set_id=gacha_set.id,
                tag_id=(
                    set_tag_map[prize_data.tag_local_id]
                    if prize_data.tag_local_id is not None
                    else None
                ),
                name=prize_data.name,
                description=prize_data.description,
                weight=prize_data.weight,
                is_lose=prize_data.is_lose,
                lose_message=prize_data.lose_message,
                point_value=prize_data.point_value,
                file_id=None,
            )
            if payload.with_text_prizes and not prize_data.is_lose:
                # 名前だけの景品は受け取りページに出ないので、名前のテキスト景品を作って紐付ける
                text_file = File(
                    project_id=project.id, filename="text_entry", original_name=prize_data.name,
                    file_path="", file_size=0, mime_type="text/plain", uploaded_by=user_id,
                    file_type="text", text_content=prize_data.description or prize_data.name,
                    stock_quantity=prize_data.stock_quantity,
                )
                db.add(text_file)
                await db.flush()
                prize.file_id = text_file.id
                prize_file_map[prize_data.local_id] = text_file.id
                file_objs[text_file.id] = text_file
            db.add(prize)
            await db.flush()
            prize_id_map[prize_data.local_id] = prize.id
            if not prize_data.is_lose and prize.file_id and gacha_data.local_id not in choice_placeholder:
                choice_placeholder[gacha_data.local_id] = prize.id

        if gacha_data.pity_rules:
            rules = []
            for index, rule in enumerate(gacha_data.pity_rules):
                rule = dict(rule)
                tag_refs = rule.pop("tag_local_ids", None)
                prize_refs = rule.pop("prize_local_ids", None)
                if tag_refs is not None:
                    rule["tag_ids"] = [set_tag_map[t] for t in tag_refs]
                if prize_refs is not None:
                    rule["prize_ids"] = [prize_id_map[p] for p in prize_refs]
                rule.setdefault("index", index)
                rules.append(rule)
            try:
                _validate_pity_rules(rules)
            except ValueError as e:
                raise HTTPException(status_code=422, detail=f"天井の決まりが正しくありません: {e}")
            gacha_set.pity_rules = rules
            gacha_set.pity_enabled = True

    # 引いた記録（ローカルで引いた分）をそのままリスナーの履歴に入れる
    roll_counters: dict = {}
    won_by_target: dict = {}
    used_stock: dict = {}
    bonus_used: dict = {}
    # 古い順に番号を振る（端末は新しい順に持っている、#123-5）
    ordered = sorted(enumerate(payload.draws), key=lambda x: (x[1].at is None, x[1].at.timestamp() if x[1].at else 0, -x[0]))
    for _, draw_data in ordered:
        set_id = gacha_id_map[draw_data.gacha_local_id]
        target_id = listener_id_map[draw_data.listener_local_id]
        draw = GachaDraw(gacha_set_id=set_id, target_id=target_id, kind=draw_data.kind,
                         created_at=draw_data.at if draw_data.at is not None else datetime.now(timezone.utc))
        db.add(draw)
        await db.flush()
        first = True
        draw_rolls = []
        paid_n, haipos_n = draw_data.paid_rolls, draw_data.haipos_rolls or 0
        if haipos_n > 0:
            bonus_used.setdefault((set_id, target_id), draw.id)  # 配ポスを実際に使った記録（1 人 1 回、#228）。使った引き（#445）
        for pos, result in enumerate(draw_data.results):
            # 並びの位置で有料・配ポス・天井のおまけを分ける（交換の位置も数える）。paid_rolls が無い古い形は今まで通り
            paid = paid_n is not None and pos < paid_n
            free = paid_n is not None and paid_n <= pos < paid_n + haipos_n
            if result.prize_local_id is None:
                # 好きな物と交換の権利（#123-3）。配信者が回す画面の「交換待ち」で選ぶ
                if result.is_pity and draw_data.gacha_local_id in choice_placeholder:
                    db.add(GachaPityGrant(gacha_set_id=set_id, target_id=target_id, gacha_prize_id=choice_placeholder[draw_data.gacha_local_id],
                                          draw_id=draw.id))
                continue
            key = (set_id, target_id)
            roll_counters[key] = roll_counters.get(key, 0) + 1
            fid = prize_file_map.get(result.prize_local_id)
            if fid:
                won_by_target.setdefault((target_id, set_id), set()).add(fid)
                used_stock[fid] = used_stock.get(fid, 0) + 1
            draw_rolls.append(dict(
                gacha_prize_id=prize_id_map[result.prize_local_id],
                roll_number=roll_counters[key],
                is_pity=result.is_pity,
                is_free_draw=free,
                is_comp=draw_data.kind == "comp",
                is_swap=paid and result.is_pity,
                pt_spent=draw_data.pt_spent if first else 0,
            ))
            first = False
        # 1 回の引きは 1 行（2026-11-22）
        await roll_store.write_draw(db, gacha_set_id=set_id, target_id=target_id, rolls=draw_rolls, draw=draw)

    for (set_id, target_id), used_draw_id in sorted(bonus_used.items()):
        db.add(DistributionBonusUse(gacha_set_id=set_id, target_id=target_id, draw_id=used_draw_id))

    # 記録から消えた分の累計（#228）は開始値の 1 行に。同じ参加にまとまるリスナーは足し合わせる。ダミーの引きは作らない
    starts: dict = {}
    for gid, by_listener in (payload.tallies or {}).items():
        for lid, t in by_listener.items():
            key = (gacha_id_map[gid], listener_id_map[lid])
            row = starts.setdefault(key, GachaTargetTally(gacha_set_id=key[0], target_id=key[1], paid_rolls=0, pt_spent=0,
                                                         haipos_used=False, prizes={}, source="local_import"))
            row.paid_rolls += t.paid
            row.pt_spent += t.pt  # 開始値の pt は累計 pt の天井にだけ使う。コンプの pt（comp_pt）は数えない（端末と同じ、#560）
            row.haipos_used = row.haipos_used or t.haipos > 0
            prizes = dict(row.prizes)
            for plid, n in t.prizes.items():
                if n > 0:
                    k = str(prize_id_map[plid])
                    prizes[k] = prizes.get(k, 0) + n
                    fid = prize_file_map.get(plid)
                    if fid:
                        used_stock[fid] = used_stock.get(fid, 0) + n
            row.prizes = prizes
    db.add_all(starts.values())

    # 在庫: 端末は上限を持ち、サーバーは残りを持つ。配った分を引く（#123-1）。累計の分も
    for fid, n in used_stock.items():
        f = file_objs.get(fid)
        if f is not None and f.stock_quantity is not None:
            f.stock_quantity = max(0, f.stock_quantity - n)

    await db.commit()
    from app.services.gacha_engine import sync_target_distribution
    for (target_id, set_id), fids in won_by_target.items():
        await sync_target_distribution(db=db, target_id=target_id, project_id=project.id, file_ids=sorted(fids), gacha_set_id=set_id)
    await db.refresh(project)

    return {
        "project_id": project.id,
        "id_mappings": {
            "tags": tag_id_map,
            "listeners": listener_id_map,
            "gachas": gacha_id_map,
            "prizes": prize_id_map,
        },
    }


async def get_user_projects(
    db: AsyncSession,
    user_id: int
) -> List[Project]:
    """
    Get all projects owned by a user.

    Returns list of projects.
    """
    result = await db.execute(
        select(Project)
        .where(Project.created_by == user_id)
        .order_by(Project.created_at.desc())
    )

    return list(result.scalars().all())


async def is_project_owner(db: AsyncSession, user_id: int, project_id: int) -> bool:
    """Check if a user is the owner of a project."""
    result = await db.execute(
        select(Project).where(
            Project.id == project_id,
            Project.created_by == user_id
        )
    )
    return result.scalar_one_or_none() is not None


async def refuse_solo(db: AsyncSession, project_id: int) -> None:
    """単体のガチャの隠れたイベント（#346 案 A、ガチャちょうど 1 個）では、ガチャを作る・写す・入れる・外へ出すをしない。"""
    if await db.scalar(select(Project.is_solo).where(Project.id == project_id)):
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="イベントが見つかりません")


async def verify_project_access(
    db: AsyncSession,
    user_id: int,
    project_id: int
) -> Project:
    """
    Verify user has access to project and return it.
    Raises HTTPException if no access.
    """
    project = await get_project_by_id(db, project_id)

    if not project:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="イベントが見つかりません"
        )

    if not await is_project_owner(db, user_id, project_id):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="このイベントへのアクセス権限がありません"
        )

    return project


async def archive_project(
    db: AsyncSession,
    project_id: int,
    user_id: int
) -> Project:
    """Archive a project."""
    project = await verify_project_access(db, user_id, project_id)

    project.status = ProjectStatus.ARCHIVED.value
    await db.commit()
    await db.refresh(project)

    return project


async def unarchive_project(
    db: AsyncSession,
    project_id: int,
    user_id: int
) -> Project:
    """アーカイブから戻す（#352）。記録・受け取りリンクはアーカイブ中も変わらない。"""
    project = await verify_project_access(db, user_id, project_id)

    project.status = ProjectStatus.ACTIVE.value
    await db.commit()
    await db.refresh(project)

    return project


TOUCH_EVERY = timedelta(minutes=1)


async def touch_project_used(
    db: AsyncSession,
    project_id: int,
    *,
    project: Optional[Project] = None,
    commit: bool = True,
) -> None:
    """持ち主がイベントを使った時刻を残す（#352）。1 分以内なら書かない。updated_at は変えない。"""
    now = datetime.now(timezone.utc)
    if project is not None and project.last_used_at is not None:
        last = project.last_used_at
        if last.tzinfo is None:
            last = last.replace(tzinfo=timezone.utc)
        if last >= now - TOUCH_EVERY:
            return
    r = await db.execute(
        update(Project)
        .where(Project.id == project_id,
               or_(Project.last_used_at.is_(None), Project.last_used_at < now - TOUCH_EVERY))
        .values(last_used_at=now, updated_at=Project.updated_at)
        .execution_options(synchronize_session=False)
    )
    if r.rowcount:
        if project is not None:
            project.last_used_at = now
        if commit:
            await db.commit()


MY_SORTS = ("used", "created", "name")


async def list_my_projects(
    db: AsyncSession,
    user_id: int,
    *,
    q: Optional[str] = None,
    status_filter: Optional[str] = None,
    sort: Optional[str] = None,
    page: Optional[int] = None,
    page_size: Optional[int] = None,
) -> tuple[List[Project], int]:
    """自分のイベントの一覧（#352）。引数がすべて無ければ今と同じ（全件・作った順の新しい順）。
    sort を指定したときはピン留めを先に。q はイベント名・説明で探す（自分の一覧なので配信者は自分だけ）。"""
    cond = [Project.created_by == user_id, Project.is_solo == False]  # noqa: E712 単体のガチャの隠れたイベント（#346 案 A）は出さない
    if status_filter in ("active", "archived"):
        cond.append(Project.status == status_filter)
    if q and q.strip():
        like = f"%{q.strip()}%"
        cond.append(or_(Project.name.ilike(like), Project.description.ilike(like)))
    total = int(await db.scalar(select(func.count(Project.id)).where(*cond)) or 0)
    stmt = select(Project).where(*cond)
    if sort in MY_SORTS:
        order = [Project.pinned.desc()]
        if sort == "used":
            # まだ使っていない物は後ろ。同じなら新しく作った順
            order += [Project.last_used_at.is_(None), Project.last_used_at.desc(), Project.created_at.desc()]
        elif sort == "created":
            order += [Project.created_at.desc()]
        else:
            order += [func.lower(Project.name).asc()]
        stmt = stmt.order_by(*order, Project.id.desc())
    else:
        stmt = stmt.order_by(Project.created_at.desc())
    if page_size:
        stmt = stmt.offset(((page or 1) - 1) * page_size).limit(page_size)
    return list((await db.scalars(stmt)).all()), total


async def project_counts(db: AsyncSession, user_id: int, project_ids: List[int]) -> dict:
    """一覧の件数をまとめて取る（#352、1 件ずつ数えない）。景品ライブラリは配信者の物なので全部同じ数。"""
    if not project_ids:
        return {}
    tc = dict((await db.execute(
        select(Target.project_id, func.count(Target.id))
        .where(Target.project_id.in_(project_ids), Target.is_archived == False)  # noqa: E712
        .group_by(Target.project_id))).all())
    gc = dict((await db.execute(
        select(GachaSet.project_id, func.count(GachaSet.id))
        .where(GachaSet.project_id.in_(project_ids))
        .group_by(GachaSet.project_id))).all())
    fc = int(await db.scalar(select(func.count(File.id)).where(File.owner_id == user_id)) or 0)
    return {pid: {"target_count": int(tc.get(pid, 0)), "gacha_set_count": int(gc.get(pid, 0)), "file_count": fc}
            for pid in project_ids}


async def update_project(
    db: AsyncSession,
    project_id: int,
    user_id: int,
    name: Optional[str] = None,
    description: Optional[str] = None,
    is_public: Optional[bool] = None,
    password: Optional[str] = None,
    allow_search: Optional[bool] = None,
    pinned: Optional[bool] = None
) -> Project:
    """Update project settings."""
    project = await verify_project_access(db, user_id, project_id)

    if name is not None:
        project.name = name
    if description is not None:
        project.description = description
    if is_public is not None:
        project.is_public = is_public
    if password is not None:
        project.password = hashlib.sha256(password.encode()).hexdigest() if password else None
    if allow_search is not None:
        project.allow_search = allow_search
    if pinned is not None:
        project.pinned = pinned

    await db.commit()
    await db.refresh(project)

    return project


async def delete_project(
    db: AsyncSession,
    project_id: int,
    user_id: int
) -> None:
    """
    企画（イベント）の分だけを消す。全体の持ち物（景品ファイル・リスナーの人）は残す。

    Deletes in order: PityGrants → GachaRolls → GachaDraws → Distributions → GachaPrizes → GachaSets → Targets(参加) → PrizeTags → Project
    """
    project = await verify_project_access(db, user_id, project_id)

    await delete_project_children(db, project_id)

    # 9. 景品ファイルは配信者の持ち物（景品ライブラリ）なので消さない。上げたイベントの記録だけ空にする。
    #    リスナー（人、listeners）も全体の名簿なので消さない（消えるのはこの企画への参加 targets だけ）
    files = await db.execute(
        select(File).where(File.project_id == project_id)
    )
    for file in files.scalars().all():
        file.project_id = None

    # 10. Delete the Project
    await db.delete(project)
    await db.commit()


async def delete_project_children(db: AsyncSession, project_id: int) -> None:
    """
    イベントの下の行（ガチャ・天井の付与・引き・配布・景品・参加・レアリティ）を、外部キーの順に消す。
    イベント本体とファイルは呼ぶ側で扱う。commit はしない（イベントの削除とサイト管理の利用者の削除で共通、#538）。
    """
    # 1. Get all gacha_set IDs for this project
    gacha_set_ids_result = await db.execute(
        select(GachaSet.id).where(GachaSet.project_id == project_id)
    )
    gacha_set_ids = [row[0] for row in gacha_set_ids_result.fetchall()]

    # 履歴から直した記録（A-1）は引き・イベントを指しているので、先に消す
    from sqlalchemy import delete as _del
    from app.models.gacha import GachaDrawLog
    await db.execute(_del(GachaDrawLog).where(GachaDrawLog.project_id == project_id))

    if gacha_set_ids:
        # 2. Delete pity grants and get all prize IDs for deletion reference
        pity_grants = await db.execute(
            select(GachaPityGrant).where(GachaPityGrant.gacha_set_id.in_(gacha_set_ids))
        )
        for grant in pity_grants.scalars().all():
            await db.delete(grant)

        deferred_grants = await db.execute(
            select(DeferredPityGrant).where(DeferredPityGrant.gacha_set_id.in_(gacha_set_ids))
        )
        for grant in deferred_grants.scalars().all():
            await db.delete(grant)

        prize_ids_result = await db.execute(
            select(GachaPrize.id).where(GachaPrize.gacha_set_id.in_(gacha_set_ids))
        )
        prize_ids = [row[0] for row in prize_ids_result.fetchall()]

        # 3. Delete GachaRolls and GachaDraws
        from sqlalchemy import delete as sa_delete
        from app.models.gacha import GachaDrawItem
        await db.execute(sa_delete(GachaDrawItem).where(GachaDrawItem.gacha_set_id.in_(gacha_set_ids)))
        if prize_ids:
            rolls = await db.execute(
                select(GachaRoll).where(GachaRoll.gacha_prize_id.in_(prize_ids))
            )
            for roll in rolls.scalars().all():
                await db.delete(roll)

        # 取り消した引きの pt の消費は、引きを消すと数え直されるので先に消す（#561）
        from app.services.pt_balance import delete_voided_draw_entries
        await delete_voided_draw_entries(db, gacha_set_ids)

        draws = await db.execute(
            select(GachaDraw).where(GachaDraw.gacha_set_id.in_(gacha_set_ids))
        )
        for draw in draws.scalars().all():
            await db.delete(draw)

        # 4. Delete Distributions for this project
        distributions = await db.execute(
            select(Distribution).where(Distribution.project_id == project_id)
        )
        for dist in distributions.scalars().all():
            await db.delete(dist)

        # 5. Delete GachaPrizes
        prizes = await db.execute(
            select(GachaPrize).where(GachaPrize.gacha_set_id.in_(gacha_set_ids))
        )
        for prize in prizes.scalars().all():
            await db.delete(prize)

        # 6. Delete GachaSets
        # 1 つずつ db.delete すると、ガチャ同士の source_set（コピー元）を読みに行き lazy="raise" で 500 になっていた（2 つ以上で必ず）。
        # まとめて消す。他のガチャ（他のイベントにコピーした物を含む）のコピー元がここなら、コピー元の印だけ空にする
        from sqlalchemy import delete as _del, update as _upd
        await db.flush()
        # レアリティはガチャごと（2026-11-27）でガチャを指すので、ガチャより先に消す
        await db.execute(_del(PrizeTag).where(PrizeTag.project_id == project_id))
        await db.execute(_upd(GachaSet).where(GachaSet.source_set_id.in_(gacha_set_ids)).values(source_set_id=None))
        await db.execute(_del(GachaSet).where(GachaSet.id.in_(gacha_set_ids)))
    else:
        # Still delete distributions even if no gacha sets
        distributions = await db.execute(
            select(Distribution).where(Distribution.project_id == project_id)
        )
        for dist in distributions.scalars().all():
            await db.delete(dist)

    # 7. Delete Targets
    targets = await db.execute(
        select(Target).where(Target.project_id == project_id)
    )
    for target in targets.scalars().all():
        await db.delete(target)

    # 8. Delete PrizeTags for this project
    prize_tags = await db.execute(
        select(PrizeTag).where(PrizeTag.project_id == project_id)
    )
    for tag in prize_tags.scalars().all():
        await db.delete(tag)
    await db.flush()
