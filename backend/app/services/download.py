"""
Download service for file distribution.
Target-based download system using dl_token.
"""
from datetime import datetime, timezone
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select
from sqlalchemy.orm import selectinload
from typing import Optional, List, Iterator

from app.models.target import Target
from app.models.project import Project
from app.models.user import User
from app.models.distribution import Distribution
from app.models.file import File
from app.utils.zip_generator import generate_zip_stream, get_zip_filename
from app.utils.dl_token import is_lookupable_dl_token


async def get_target_by_dl_token(
    db: AsyncSession,
    dl_token: str
) -> Optional[Target]:
    """Get a target by download token. 期限の切れたゲストのリンクは 410（#389）。

    トークンの形が違えば DB に問い合わせず None（#519）。
    """
    if not is_lookupable_dl_token(dl_token):
        # NUL などを PostgreSQL（asyncpg）に渡すと 500 になるので、ここで止める
        return None
    from app.services.guest_links import refuse_expired
    result = await db.execute(
        select(Target)
        .options(
            selectinload(Target.project).selectinload(Project.owner)
        )
        .where(Target.dl_token == dl_token)
    )
    target = result.scalar_one_or_none()
    refuse_expired(target)
    return target


def build_download_info_response(
    target: Target,
    project: Project,
    streamer: User,
    files: list[File],
) -> dict:
    """Build download info without private streamer details."""
    if target.is_archived:
        return {
            "target_name": target.archived_name,
            "is_archived": True,
            "message": "このリンクは無効化されています",
        }

    return {
        "target_name": target.name,
        "project_name": project.name,
        "streamer_name": streamer.username,
        "is_archived": False,
        "file_count": len(files),
        "files": [
            {
                "id": file.id,
                "original_name": file.original_name,
                "file_size": file.file_size,
            }
            for file in files
        ],
    }


async def get_distribution_by_target(
    db: AsyncSession,
    target_id: int,
    project_id: int
) -> Optional[Distribution]:
    """Get distribution for a target in a project."""
    result = await db.execute(
        select(Distribution)
        .where(
            Distribution.target_id == target_id,
            Distribution.project_id == project_id
        )
    )
    return result.scalar_one_or_none()


async def get_files_for_target(
    db: AsyncSession,
    target_id: int,
    gacha_set_id: Optional[int] = None,
    draw: Optional[str] = None,
) -> List[File]:
    """Get all downloadable (non-text) files won by a target.
    Optionally filtered by gacha_set_id, or by one draw (履歴の d<引き>・r<行>).
    Also includes common files if neither filter is applied.
    ファイルはその人の割当で解決する（#383）。
    """
    from app.models.gacha import GachaPrize
    from app.models.target import Target
    from app.services import prize_override, roll_store

    # Build query for non-lose, non-text file IDs from rolls（古い形・新しい形とも roll_store.lines）
    L = roll_store.lines()
    fid = prize_override.file_id()
    query = (
        prize_override.join(select(fid).select_from(L), L)
        .join(File, File.id == fid)
        .where(
            L.c.target_id == target_id,
            GachaPrize.is_lose == False,
            File.file_type != 'text'
        )
    )
    if gacha_set_id is not None:
        query = query.where(L.c.gacha_set_id == gacha_set_id)
    if draw is not None:
        query = query.where(*roll_store.draw_key_conds(draw, L.c, L.c.rolled_at))
    query = query.distinct()

    result = await db.execute(query)
    file_ids = [row[0] for row in result.fetchall()]

    # If not filtering by gacha_set or draw, also include common files
    if gacha_set_id is None and draw is None:
        target_result = await db.execute(
            select(Target).where(Target.id == target_id)
        )
        target = target_result.scalar_one_or_none()
        if target and target.common_files:
            # Add common file IDs that are not text files
            common_files_result = await db.execute(
                select(File.id).where(
                    File.id.in_(target.common_files),
                    File.file_type != 'text'
                )
            )
            common_file_ids = [row[0] for row in common_files_result.fetchall()]
            file_ids.extend([fid for fid in common_file_ids if fid not in file_ids])

    if not file_ids:
        return []

    # Get file objects
    files_result = await db.execute(
        select(File).where(File.id.in_(file_ids))
    )
    return list(files_result.scalars().all())


async def mark_target_info_opened(
    db: AsyncSession,
    target: Target,
) -> None:
    """Record the first successful download-info open for an active target."""
    if target.receive_last_opened_at is None:
        target.receive_last_opened_at = datetime.now(timezone.utc)
        await db.commit()


async def mark_distribution_downloaded(
    db: AsyncSession,
    distribution: Distribution
) -> None:
    """Mark a distribution as downloaded."""
    distribution.is_downloaded = True
    distribution.downloaded_at = datetime.now(timezone.utc)
    await db.commit()


async def prepare_target_download(
    db: AsyncSession,
    dl_token: str,
    gacha_set_id: Optional[int] = None
) -> Optional[dict]:
    """
    Prepare a streaming download for target by dl_token.
    Optionally scoped to a single gacha set.

    Returns dict with:
    - zip_stream: Iterator[bytes] streaming ZIP content
    - filename: Suggested filename for download
    - target: Target record

    Returns None if token is invalid, archived, or no files.
    """
    target = await get_target_by_dl_token(db, dl_token)

    if not target or target.is_archived:
        return None

    files = await get_files_for_target(db, target.id, gacha_set_id=gacha_set_id)

    if not files:
        return None

    # Generate filename with target name
    if gacha_set_id is not None:
        filename = f"{target.name}_set{gacha_set_id}_prizes.zip"
    else:
        filename = f"{target.name}_prizes.zip"

    # Update distribution if exists
    distribution = await get_distribution_by_target(db, target.id, target.project_id)
    if distribution:
        await mark_distribution_downloaded(db, distribution)

    return {
        "zip_stream": generate_zip_stream(files),
        "filename": filename,
        "target": target
    }


# Legacy function for backward compatibility (can be removed later)
async def get_distribution_by_token(
    db: AsyncSession,
    token: str
) -> Optional[Distribution]:
    """Get a distribution by download token (legacy)."""
    # This is kept for backward compatibility but should not be used
    # in the new Target-based system
    return None
