"""
Target service for managing gacha recipients.
"""
from datetime import datetime, timezone
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import and_, case, distinct, func, or_, select
from sqlalchemy.orm import selectinload
from typing import Optional, List
from fastapi import HTTPException, status

from app.models.project import Project
from app.models.target import Target
from app.models.gacha import GachaRoll, GachaPrize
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


async def get_project_targets_with_stats(
    db: AsyncSession,
    project_id: int,
    owner_user_id: int,
    include_archived: bool = False
) -> List[tuple[Target, dict]]:
    """Get project targets and their gacha statistics with one aggregation query."""
    target_join_condition = Target.project_id == Project.id
    if not include_archived:
        target_join_condition &= Target.is_archived.is_(False)

    query = (
        select(
            Target,
            func.count(distinct(GachaRoll.id)).label("prize_count"),
            func.count(
                distinct(
                    case(
                        (GachaPrize.is_lose.is_(False), GachaPrize.file_id),
                        else_=None,
                    )
                )
            ).label("file_count"),
            func.coalesce(
                func.sum(
                    GachaRoll.pt_spent
                    + case(
                        (
                            and_(
                                GachaRoll.pt_spent == 0,
                                GachaRoll.roll_number > 1,
                            ),
                            5,
                        ),
                        else_=0,
                    )
                ),
                0,
            ).label("total_pt_spent"),
        )
        .join_from(
            Project,
            Target,
            target_join_condition,
            isouter=True,
        )
        .outerjoin(GachaRoll, GachaRoll.target_id == Target.id)
        .outerjoin(GachaPrize, GachaPrize.id == GachaRoll.gacha_prize_id)
        .where(
            Project.id == project_id,
            Project.created_by == owner_user_id,
        )
        .group_by(Target)
        .order_by(Target.created_at)
    )

    if not include_archived:
        query = query.where(Target.is_archived == False)

    result = await db.execute(query)
    return [
        (
            row.Target,
            {
                "prize_count": row.prize_count,
                "file_count": row.file_count,
                "total_pt_spent": row.total_pt_spent,
            },
        )
        for row in result.all()
    ]


async def create_target(
    db: AsyncSession,
    project_id: int,
    name: str
) -> Target:
    """Create a new target with a unique name in the project."""
    # Check for duplicate name in active targets
    existing = await db.execute(
        select(Target).where(
            Target.project_id == project_id,
            Target.name == name,
            Target.is_archived == False
        )
    )
    if existing.scalar_one_or_none():
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"「{name}」は既に存在します。別の名前を使用してください。"
        )

    target = Target(
        project_id=project_id,
        name=name,
        dl_token=Target.generate_dl_token()
    )

    db.add(target)
    await db.commit()
    await db.refresh(target)

    return target


async def update_target_name(
    db: AsyncSession,
    target_id: int,
    new_name: str,
    project_id: Optional[int] = None
) -> Target:
    """Update a target's name. Optionally validate target belongs to project."""
    target = await get_target_by_id(db, target_id, project_id)

    if not target:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="対象者が見つかりません"
        )

    if target.is_archived:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="アーカイブされた対象者の名前は変更できません"
        )

    # Check for duplicate name in active targets
    existing = await db.execute(
        select(Target).where(
            Target.project_id == target.project_id,
            Target.name == new_name,
            Target.is_archived == False,
            Target.id != target_id
        )
    )
    if existing.scalar_one_or_none():
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"「{new_name}」は既に存在します。別の名前を使用してください。"
        )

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
    mangled_name = f"{original_name}_archived_{timestamp}"

    target.is_archived = True
    target.archived_at = datetime.now(timezone.utc)
    target.archived_name = original_name   # ← 元の名前を保存
    target.name = mangled_name             # ← 名前を変えて元名を解放

    # Invalidate DL token by replacing with a new random token
    # (old DL URL stops working; "invalidated_" prefix was causing VARCHAR(64) overflow)
    target.dl_token = Target.generate_dl_token()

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
    target_id: int
) -> dict:
    """Get prize statistics for a target."""
    # Get all rolls for this target
    result = await db.execute(
        select(GachaRoll)
        .options(selectinload(GachaRoll.prize))
        .where(GachaRoll.target_id == target_id)
    )
    rolls = list(result.scalars().all())

    prize_count = len(rolls)
    file_ids = set()

    for roll in rolls:
        if not roll.prize.is_lose and roll.prize.file_id:
            file_ids.add(roll.prize.file_id)

    return {
        "prize_count": prize_count,
        "file_count": len(file_ids),
        "file_ids": list(file_ids)
    }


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

    # Get all non-lose rolls (file-linked and file-less prizes alike)
    result = await db.execute(
        select(GachaRoll)
        .options(
            selectinload(GachaRoll.prize),
            selectinload(GachaRoll.gacha_set)
        )
        .where(
            GachaRoll.target_id == target.id,
            GachaPrize.is_lose == False
        )
        .join(GachaPrize)
        .order_by(GachaRoll.rolled_at.desc())
    )
    rolls = list(result.scalars().all())

    # Build the entry list per won column (gacha set × tag).
    # 同一ファイルを別タグ/別セットで獲得した場合、それぞれの欄に表示する
    # （ダウンロードzipはロール存在ベースで全ファイルを含むため、表示を
    #   実ダウンロードと一致させる）。同一(セット,タグ,ファイル)の重複
    # ロールだけ 1 エントリにまとめる。
    seen_entries = set()
    files = []
    text_entries = []

    for roll in rolls:
        prize = roll.prize
        tag_id = prize.tag.id if prize.tag else None
        tag_name = prize.tag.name if prize.tag else None

        if prize.file:
            key = (roll.gacha_set_id, prize.tag_id, prize.file_id)
            if key in seen_entries:
                continue
            seen_entries.add(key)

            f = prize.file
            entry = {
                "id": f.id,
                "original_name": f.original_name,
                "file_size": f.file_size,
                "mime_type": f.mime_type,
                "won_at": roll.rolled_at,
                "gacha_set_name": roll.gacha_set.name,
                "gacha_set_id": roll.gacha_set.id,
                "file_type": f.file_type,
                "text_content": f.text_content,
                "tag_id": tag_id,
                "tag_name": tag_name,
            }
            if f.file_type == 'text':
                text_entries.append(entry)
            else:
                files.append(entry)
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
            })

    # 合計（件数・サイズ）はユニークファイル基準に保つ（DL全体の実態と一致）
    unique_downloadable = {
        roll.prize.file_id: roll.prize.file.file_size
        for roll in rolls
        if roll.prize.file and roll.prize.file.file_type != 'text'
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
    
    # Verify file exists and belongs to same project
    file_result = await db.execute(
        select(File).where(File.id == file_id, File.project_id == project_id)
    )
    file = file_result.scalar_one_or_none()
    if not file:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="ファイルが見つかりません"
        )
    
    # Initialize common_files if None
    common_files = target.common_files or []
    
    # Add file if not already present
    if file_id not in common_files:
        common_files.append(file_id)
        target.common_files = common_files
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
    common_files = target.common_files or []
    if file_id in common_files:
        common_files.remove(file_id)
        target.common_files = common_files if common_files else None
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
