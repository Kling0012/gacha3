"""
Target service for managing gacha recipients.
"""
from datetime import datetime, timezone
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, func, or_
from sqlalchemy.orm import selectinload
from typing import Optional, List, Sequence
from fastapi import HTTPException, status
from app.services.names import name_key

from app.models.target import Target
from app.models.gacha import GachaRoll, GachaPrize, GachaSet, prize_display_key
from app.services import roll_store
from app.models.distribution import Distribution
from app.models.file import File


async def get_target_by_id(
    db: AsyncSession,
    target_id: int,
    project_id: Optional[int] = None
) -> Optional[Target]:
    """Get a target by ID, optionally filtering by project."""
    query = select(Target).where(Target.id == target_id)

    if project_id:
        query = query.where(Target.project_id == project_id)

    result = await db.execute(query)
    return result.scalar_one_or_none()


async def get_target_by_token(
    db: AsyncSession,
    dl_token: str
) -> Optional[Target]:
    """Get a target by download token."""
    result = await db.execute(
        select(Target).where(Target.dl_token == dl_token)
    )
    return result.scalar_one_or_none()


async def get_project_targets(
    db: AsyncSession,
    project_id: int,
    include_archived: bool = False
) -> List[Target]:
    """Get all targets for a project."""
    query = select(Target).where(Target.project_id == project_id)

    if not include_archived:
        query = query.where(Target.is_archived == False)

    query = query.order_by(Target.created_at)
    result = await db.execute(query)
    return list(result.scalars().all())


async def ensure_name_free(db: AsyncSession, project_id: int, name: str, exclude_id: Optional[int] = None) -> None:
    """同じ名前の判定は配信者全体の「人」で（D1）。exclude_id は target の id（その人自身は除く）。"""
    from app.services.listeners import ensure_listener_name_free, project_owner_id
    lid = None
    if exclude_id is not None:
        lid = await db.scalar(select(Target.listener_id).where(Target.id == exclude_id))
    await ensure_listener_name_free(db, await project_owner_id(db, project_id), name, exclude_id=lid)


async def create_target(
    db: AsyncSession,
    project_id: int,
    name: str,
    listener_id: Optional[int] = None,
) -> Target:
    """このイベントにリスナーを足す。listener_id があれば既にいる人の参加、無ければ新しい人を作る。"""
    from app.models.listener import Listener
    from app.services.listeners import get_or_add_listener, join_project, project_owner_id
    owner = await project_owner_id(db, project_id)
    if listener_id is not None:
        lis = await db.get(Listener, listener_id)
        if lis is None or lis.owner_id != owner:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="メンバーが見つかりません")
        target = await join_project(db, project_id, lis)
    else:
        # 名簿にいる人ならその人の参加だけ、いなければ名簿に作って参加。もう参加者なら止める（選ぶのは listener_id で）
        lis = await get_or_add_listener(db, owner, name)
        here = await db.scalar(select(Target).where(Target.project_id == project_id, Target.listener_id == lis.id, Target.is_archived.is_(False)))
        if here is not None:
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=f"「{lis.name}」はもうこのイベントの参加者です")
        target = await join_project(db, project_id, lis)
    await db.commit()
    await db.refresh(target)
    return target


async def update_target_name(
    db: AsyncSession,
    target_id: int,
    new_name: str,
    project_id: Optional[int] = None
) -> Target:
    """名前を変える。名前は人の物なので、その人の他のイベントの名前もそろう。"""
    from app.models.listener import Listener
    from app.services.listeners import rename_listener
    target = await get_target_by_id(db, target_id, project_id)
    if not target:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="対象者が見つかりません")
    if target.is_archived:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="アーカイブされた対象者の名前は変更できません")
    await ensure_name_free(db, target.project_id, new_name, exclude_id=target_id)
    lis = await db.get(Listener, target.listener_id) if target.listener_id else None
    if lis is not None:
        await rename_listener(db, lis, new_name)
    target.name = new_name
    await db.commit()
    await db.refresh(target)
    return target


async def archive_target(
    db: AsyncSession,
    target_id: int,
    project_id: Optional[int] = None
) -> Target:
    """
    Archive a target (soft delete).
    - Renames to "{name}_archived_{timestamp}"
    - Keeps roll history
    - Invalidates DL link
    """
    target = await get_target_by_id(db, target_id, project_id)

    if not target:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="対象者が見つかりません"
        )

    if target.is_archived:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="既にアーカイブされています"
        )

    # Store original name, rename target to free up the name for reuse
    original_name = target.name
    timestamp = datetime.now(timezone.utc).strftime("%Y%m%d_%H%M%S")
    suffix = f"_archived_{timestamp}"
    # 名前の列（VARCHAR(255)）に収まるよう、元の名前を切ってから付け足す。元の名前は archived_name に切らずに残す（#539）
    name_max = Target.__table__.c.name.type.length
    mangled_name = f"{original_name[:name_max - len(suffix)]}{suffix}"

    target.is_archived = True
    target.archived_at = datetime.now(timezone.utc)
    target.archived_name = original_name   # ← 元の名前を保存
    target.name = mangled_name             # ← 名前を変えて元名を解放

    # Invalidate DL token by replacing with a new random token
    # (old DL URL stops working; "invalidated_" prefix was causing VARCHAR(64) overflow)
    target.rotate_dl_token()  # 短い別名も一緒に変わる

    # 人（D1）: 他のイベントに有効な参加が残っていなければ、人もアーカイブ（名前が空き、検索に出なくなる）
    if target.listener_id:
        from app.models.listener import Listener
        await db.flush()
        left = await db.scalar(select(func.count(Target.id)).where(Target.listener_id == target.listener_id, Target.is_archived == False))  # noqa: E712
        lis = await db.get(Listener, target.listener_id)
        if lis is not None and not left:
            lis.is_archived, lis.archived_at = True, target.archived_at

    await db.commit()
    await db.refresh(target)

    return target


async def rotate_target_dl_token(
    db: AsyncSession,
    target_id: int,
    project_id: Optional[int] = None
) -> Target:
    """Rotate the download token for a target."""
    target = await get_target_by_id(db, target_id, project_id)

    if not target:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="対象者が見つかりません"
        )

    if target.is_archived:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="アーカイブされた対象者のDLリンクは変更できません"
        )

    target.rotate_dl_token()
    await db.commit()
    await db.refresh(target)

    return target


async def get_target_prize_stats(
    db: AsyncSession,
    target_ids,
    project_id: Optional[int] = None,
) -> dict:
    """対象者 1 人分、または対象者 ID の一覧の当たり数を返す。ファイルはその人の割当で解決する（#383）。"""
    from app.services import prize_override
    fid = prize_override.file_id()
    if isinstance(target_ids, int):
        target_id = target_ids
        L = roll_store.lines(cols=("target_id", "gacha_prize_id"))
        prize_count = int(await db.scalar(select(roll_store.total(L)).where(L.c.target_id == target_id)) or 0)
        file_ids = set((await db.execute(
            prize_override.join(select(fid).select_from(L), L)
            .where(L.c.target_id == target_id, GachaPrize.is_lose == False, fid.isnot(None))  # noqa: E712
            .distinct()
        )).scalars().all())
        return {"prize_count": prize_count, "file_count": len(file_ids), "file_ids": list(file_ids)}

    ids = list(target_ids)
    if not ids:
        return {}
    L = roll_store.lines(cols=("target_id", "gacha_prize_id"))
    filters = [L.c.target_id.in_(ids)]
    if project_id is not None:
        filters.append(Target.project_id == project_id)
    counts = (await db.execute(
        select(L.c.target_id, roll_store.total(L))
        .join(Target, Target.id == L.c.target_id)
        .where(*filters)
        .group_by(L.c.target_id)
    )).all()
    file_filters = [L.c.target_id.in_(ids), GachaPrize.is_lose == False, fid.isnot(None)]  # noqa: E712
    if project_id is not None:
        file_filters.append(Target.project_id == project_id)
    file_rows = (await db.execute(
        prize_override.join(select(L.c.target_id, fid).select_from(L).join(Target, Target.id == L.c.target_id), L)
        .where(*file_filters)
        .distinct()
    )).all()
    files_by_target: dict[int, set[int]] = {}
    for target_id, file_id in file_rows:
        files_by_target.setdefault(target_id, set()).add(file_id)
    return {
        target_id: {
            "prize_count": int(count or 0),
            "file_count": len(files_by_target.get(target_id, set())),
            "file_ids": sorted(files_by_target.get(target_id, set())),
        }
        for target_id, count in counts
    }

async def get_project_target_prize_stats(
    db: AsyncSession,
    project_id: int,
    target_ids: Optional[List[int]] = None,
) -> dict[int, dict]:
    """対象者ごとの当たり数をまとめて数える（一覧の N+1 を避ける）。ファイルはその人の割当で解決する（#383）。"""
    if target_ids is False or (isinstance(target_ids, list) and not target_ids):
        return {}
    from app.services import prize_override
    fid = prize_override.file_id()
    L = roll_store.lines(cols=("target_id", "gacha_prize_id"))
    prize_filters = [Target.project_id == project_id]
    if target_ids is not None:
        prize_filters.append(L.c.target_id.in_(target_ids))
    prize_counts = (await db.execute(
        select(L.c.target_id, roll_store.total(L).label("prize_count"))
        .join(Target, Target.id == L.c.target_id)
        .where(*prize_filters)
        .group_by(L.c.target_id)
    )).all()
    file_filters = [Target.project_id == project_id, GachaPrize.is_lose == False, fid.isnot(None)]  # noqa: E712
    if target_ids is not None:
        file_filters.append(L.c.target_id.in_(target_ids))
    file_rows = (await db.execute(
        prize_override.join(select(L.c.target_id, fid).select_from(L).join(Target, Target.id == L.c.target_id), L)
        .where(*file_filters)
        .distinct()
    )).all()
    files_by_target: dict[int, set[int]] = {}
    for target_id, file_id in file_rows:
        files_by_target.setdefault(target_id, set()).add(file_id)
    return {
        target_id: {
            "prize_count": int(prize_count or 0),
            "file_count": len(files_by_target.get(target_id, set())),
            "file_ids": sorted(files_by_target.get(target_id, set())),
        }
        for target_id, prize_count in prize_counts
    }


async def get_project_target_pt_totals(
    db: AsyncSession,
    project_id: int
) -> dict[int, int]:
    """Get total spent points per target for all gacha sets in a project."""
    L = roll_store.lines()
    result = await db.execute(
        select(
            L.c.target_id,
            func.coalesce(func.sum(L.c.pt_spent), 0).label("total_pt_spent"),
        )
        .join(GachaSet, L.c.gacha_set_id == GachaSet.id)
        .where(GachaSet.project_id == project_id)
        .group_by(L.c.target_id)
    )
    return {
        target_id: total_pt_spent
        for target_id, total_pt_spent in result.all()
    }


async def count_targets_dl_items(
    db: AsyncSession,
    targets: Sequence[Target],
) -> dict[int, int]:
    """受け取りページに出る景品の数（ファイル・テキスト・仮置き・個別ファイル）を対象者まとめて数える。

    get_target_dl_page_data の 5 リスト（files / text_entries / pending_entries /
    common_files / common_text_entries）の合計件数と一致する。
    """
    targets_by_id = {t.id: t for t in targets}
    if not targets_by_id:
        return {}

    from app.services import prize_override

    target_ids = list(targets_by_id.keys())
    counts: dict[int, int] = {tid: 0 for tid in target_ids}

    L = roll_store.lines(cols=("target_id", "gacha_set_id", "gacha_prize_id"))
    resolved_item_id = func.coalesce(File.id, -GachaPrize.id)
    won_entries = (
        prize_override.join(
            select(
                L.c.target_id.label("target_id"),
                L.c.gacha_set_id.label("gacha_set_id"),
                GachaPrize.tag_id.label("tag_id"),
                resolved_item_id.label("item_id"),
            ).select_from(L),
            L,
        )
        .outerjoin(File, File.id == prize_override.file_id())
        .where(L.c.target_id.in_(target_ids), GachaPrize.is_lose == False)  # noqa: E712
        .distinct()
        .subquery()
    )
    won_rows = (
        await db.execute(
            select(won_entries.c.target_id, func.count())
            .group_by(won_entries.c.target_id)
        )
    ).all()
    for target_id, cnt in won_rows:
        counts[target_id] = int(cnt or 0)

    all_common_ids: set[int] = set()
    for target in targets_by_id.values():
        if target.common_files:
            all_common_ids.update(target.common_files)

    if all_common_ids:
        existing_common_ids = set(
            (await db.scalars(select(File.id).where(File.id.in_(all_common_ids)))).all()
        )
        for target_id, target in targets_by_id.items():
            if target.common_files:
                counts[target_id] += len(set(target.common_files) & existing_common_ids)

    return counts


async def get_target_dl_page_data(
    db: AsyncSession,
    dl_token: str
) -> dict:
    """
    Get all data for target's download page.
    Returns target info and list of won files with metadata.
    """
    target = await get_target_by_token(db, dl_token)

    if not target:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="無効なダウンロードリンクです"
        )
    from app.services.guest_links import refuse_expired
    refuse_expired(target)
    if target.is_archived:
        # 保管したリスナーのリンクは止めたリンク。名前だけ返し、景品（テキストの本文を含む）は出さない（#121）
        return {
            "target_name": target.archived_name or target.name, "is_archived": True,
            "files": [], "text_entries": [], "pending_entries": [], "common_files": [], "common_text_entries": [],
            "total_files": 0, "total_size": 0,
        }

    # Get all non-lose rolls (file-linked and file-less prizes alike)
    # 景品（とガチャ）ごとに一番新しく引いた時刻。1 連ずつは読まない（古い形・新しい形とも roll_store.lines）
    L = roll_store.lines()
    got = (await db.execute(
        select(L.c.gacha_set_id, L.c.gacha_prize_id, func.max(L.c.rolled_at).label("at"))
        .join(GachaPrize, L.c.gacha_prize_id == GachaPrize.id)
        .where(L.c.target_id == target.id, GachaPrize.is_lose == False)  # noqa: E712
        .group_by(L.c.gacha_set_id, L.c.gacha_prize_id)
    )).all()
    rolls = [roll_store.RollView(id=None, gacha_set_id=s, target_id=target.id, gacha_prize_id=p, roll_number=0,
                                 is_pity=False, is_free_draw=False, is_comp=False, pt_spent=0, draw_id=None, rolled_at=at)
             for s, p, at in got]
    from datetime import datetime as _dt, timezone as _tz
    _far = _dt.min.replace(tzinfo=_tz.utc)
    rolls.sort(key=lambda r: roll_store._aware(r.rolled_at) or _far, reverse=True)
    await roll_store.hydrate(db, rolls, gacha_set=True)
    # 表示順（#275）を持つガチャは、そのガチャの中を表示順にする（画面はガチャごとにまとめる）。無いガチャは新しく当てた順のまま
    ordered = set((await db.scalars(select(GachaPrize.gacha_set_id).where(
        GachaPrize.gacha_set_id.in_(list({r.gacha_set_id for r in rolls})), GachaPrize.sort_order.isnot(None)).distinct())).all())
    if ordered:
        rolls.sort(key=lambda r: prize_display_key(r.prize) if r.gacha_set_id in ordered else (False, 0, 0, 0))
    # この人が受け取るファイル（割当があれば割当、#383）
    from app.services import prize_override
    own = await prize_override.files_of(db, target.id)

    def _file(prize):
        return own.get(prize.id) or prize.file

    # Build the entry list per won column (gacha set × tag).
    # 同一ファイルを別タグ/別セットで獲得した場合、それぞれの欄に表示する
    # （ダウンロードzipはロール存在ベースで全ファイルを含むため、表示を
    #   実ダウンロードと一致させる）。同一(セット,タグ,ファイル)の重複
    # ロールだけ 1 エントリにまとめる。
    seen_entries = set()
    files = []
    text_entries = []
    pending_entries = []  # 仮置き（ファイル未設定）。古い読み手は知らない欄なので無視される

    for roll in rolls:
        prize = roll.prize
        tag_id = prize.tag.id if prize.tag else None
        tag_name = prize.tag.name if prize.tag else None
        tag_color = prize.tag.color if prize.tag else None

        f = _file(prize)
        if f:
            key = (roll.gacha_set_id, prize.tag_id, f.id)
            if key in seen_entries:
                continue
            seen_entries.add(key)

            entry = {
                "id": f.id,
                "original_name": f.original_name,
                "file_size": f.file_size,
                "mime_type": f.mime_type,
                "item_kind": f.item_kind,
                "won_at": roll.rolled_at,
                "gacha_set_name": roll.gacha_set.name,
                "gacha_set_id": roll.gacha_set.id,
                "file_type": f.file_type,
                "text_content": f.text_content,
                "tag_id": tag_id,
                "tag_name": tag_name,
                "tag_color": tag_color,
            }
            if f.file_type == 'text':
                text_entries.append(entry)
            else:
                files.append(entry)
        elif prize.is_placeholder:
            # 仮置き（ファイル未設定）の景品は名前と「準備中」で出す。ファイルを設定すると同じリンクで中身が出る
            key = (roll.gacha_set_id, prize.tag_id, -prize.id)
            if key in seen_entries:
                continue
            seen_entries.add(key)
            pending_entries.append({
                "id": -prize.id,
                "original_name": prize.name,
                "file_size": 0,
                "mime_type": None,
                "item_kind": None,
                "won_at": roll.rolled_at,
                "gacha_set_name": roll.gacha_set.name,
                "gacha_set_id": roll.gacha_set.id,
                "file_type": None,
                "text_content": None,
                "tag_id": tag_id,
                "tag_name": tag_name,
                "tag_color": tag_color,
            })
        else:
            # ファイル未紐付けの非はずれ景品（名前のみ登録されたもの）も
            # テキスト項目として表示する。当たったのにDL一覧へ一切出ない
            # 状態を救済する措置。id は files と衝突しないよう -prize.id。
            key = (roll.gacha_set_id, prize.tag_id, -prize.id)
            if key in seen_entries:
                continue
            seen_entries.add(key)

            text_entries.append({
                "id": -prize.id,
                "original_name": prize.name,
                "file_size": 0,
                "mime_type": "text/plain",
                "won_at": roll.rolled_at,
                "gacha_set_name": roll.gacha_set.name,
                "gacha_set_id": roll.gacha_set.id,
                "file_type": "text",
                "text_content": prize.description or prize.name,
                "tag_id": tag_id,
                "tag_name": tag_name,
                "tag_color": tag_color,
            })

    # 合計（件数・サイズ）はユニークファイル基準に保つ（DL全体の実態と一致）
    unique_downloadable = {
        f.id: f.file_size
        for f in (_file(roll.prize) for roll in rolls)
        if f and f.file_type != 'text'
    }
    total_size = sum(unique_downloadable.values())

    # Get common files (files added directly, not from gacha)
    common_files = []
    common_text_entries = []
    
    if target.common_files:
        from app.models.file import File as FileModel
        files_result = await db.execute(
            select(FileModel).where(FileModel.id.in_(target.common_files))
        )
        common_file_objs = list(files_result.scalars().all())
        
        for f in common_file_objs:
            entry = {
                "id": f.id,
                "original_name": f.original_name,
                "file_size": f.file_size,
                "mime_type": f.mime_type,
                "item_kind": f.item_kind,
                "won_at": None,
                "gacha_set_name": None,
                "gacha_set_id": None,
                "file_type": f.file_type,
                "text_content": f.text_content,
                "tag_id": None,
                "tag_name": None,
                "is_common": True,
                "added_at": target.updated_at or target.created_at,  # When it was added
            }
            if f.file_type == 'text':
                common_text_entries.append(entry)
            else:
                common_files.append(entry)
                total_size += f.file_size

    return {
        "target_name": target.archived_name if target.is_archived else target.name,
        "is_archived": target.is_archived,
        "files": files,
        "text_entries": text_entries,
        "pending_entries": pending_entries,
        "common_files": common_files,
        "common_text_entries": common_text_entries,
        "total_files": len(unique_downloadable) + len(common_files),
        "total_size": total_size,
    }


async def add_common_file_to_target(
    db: AsyncSession,
    target_id: int,
    file_id: int,
    project_id: int
) -> Target:
    """Add a file to target's common files list."""
    from app.models.file import File
    
    target = await get_target_by_id(db, target_id, project_id)
    if not target:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="対象者が見つかりません"
        )
    
    if target.is_archived:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="アーカイブされた対象者には追加できません"
        )
    
    # 景品ファイルはこの配信者のライブラリの物（どのイベントで上げた物でもよい）
    from app.services.file_upload import in_library_of
    file_result = await db.execute(
        select(File).where(File.id == file_id, in_library_of(project_id))
    )
    file = file_result.scalar_one_or_none()
    if not file:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="ファイルが見つかりません"
        )
    
    # Initialize common_files if None
    # JSON の list をその場で書き換えると変更が検知されず保存されないので、新しい list を入れる
    common_files = list(target.common_files or [])
    
    # Add file if not already present
    if file_id not in common_files:
        target.common_files = common_files + [file_id]
        await db.commit()
        await db.refresh(target)
    
    return target


async def remove_common_file_from_target(
    db: AsyncSession,
    target_id: int,
    file_id: int,
    project_id: int
) -> Target:
    """Remove a file from target's common files list."""
    target = await get_target_by_id(db, target_id, project_id)
    if not target:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="対象者が見つかりません"
        )
    
    if target.is_archived:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="アーカイブされた対象者からは削除できません"
        )
    
    # Remove file if present
    common_files = list(target.common_files or [])
    if file_id in common_files:
        rest = [x for x in common_files if x != file_id]
        target.common_files = rest if rest else None
        await db.commit()
        await db.refresh(target)
    
    return target


async def get_or_create_distribution(
    db: AsyncSession,
    target_id: int,
    project_id: int
) -> Distribution:
    """Get or create a distribution record for a target."""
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
            file_ids=[]
        )
        db.add(distribution)
        await db.commit()
        await db.refresh(distribution)

    return distribution
