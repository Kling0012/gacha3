"""
PrizeTag service for managing prize tags.
"""
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select
from typing import Optional, List
from fastapi import HTTPException, status

from app.models.prize_tag import PrizeTag


# Default tags to create for new projects
DEFAULT_TAGS = [
    {"name": "N", "color": "#9CA3AF", "sort_order": 0},
    {"name": "R", "color": "#3B82F6", "sort_order": 1},
    {"name": "SR", "color": "#A855F7", "sort_order": 2},
    {"name": "SSR", "color": "#F59E0B", "sort_order": 3},
    {"name": "UR", "color": "#EF4444", "sort_order": 4},
    {"name": "LR", "color": "#EC4899", "sort_order": 5},
]


async def get_project_tags(
    db: AsyncSession,
    project_id: int
) -> List[PrizeTag]:
    """Get all tags for a project, ordered by sort_order."""
    result = await db.execute(
        select(PrizeTag)
        .where(PrizeTag.project_id == project_id)
        .order_by(PrizeTag.sort_order, PrizeTag.id)
    )
    return list(result.scalars().all())


async def create_tag(
    db: AsyncSession,
    project_id: int,
    name: str,
    color: Optional[str] = None,
    probability: Optional[float] = None,
    sort_order: int = 0
) -> PrizeTag:
    """Create a new prize tag."""
    # Check for duplicate name
    existing = await db.execute(
        select(PrizeTag).where(
            PrizeTag.project_id == project_id,
            PrizeTag.name == name
        )
    )
    if existing.scalar_one_or_none():
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"タグ「{name}」は既に存在します"
        )

    tag = PrizeTag(
        project_id=project_id,
        name=name,
        color=color,
        probability=probability,
        sort_order=sort_order
    )
    db.add(tag)
    await db.commit()
    await db.refresh(tag)
    return tag


async def update_tag(
    db: AsyncSession,
    tag_id: int,
    project_id: int,
    name: Optional[str] = None,
    color: Optional[str] = None,
    probability: Optional[float] = None,
    sort_order: Optional[int] = None
) -> PrizeTag:
    """Update a prize tag."""
    result = await db.execute(
        select(PrizeTag).where(
            PrizeTag.id == tag_id,
            PrizeTag.project_id == project_id
        )
    )
    tag = result.scalar_one_or_none()
    if not tag:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="タグが見つかりません"
        )

    if name is not None and name != tag.name:
        # Check for duplicate name
        dup = await db.execute(
            select(PrizeTag).where(
                PrizeTag.project_id == project_id,
                PrizeTag.name == name,
                PrizeTag.id != tag_id
            )
        )
        if dup.scalar_one_or_none():
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"タグ「{name}」は既に存在します"
            )
        tag.name = name

    if color is not None:
        tag.color = color
    if probability is not None:
        tag.probability = probability
    if sort_order is not None:
        tag.sort_order = sort_order

    await db.commit()
    await db.refresh(tag)
    return tag


async def delete_tag(
    db: AsyncSession,
    tag_id: int,
    project_id: int
) -> bool:
    """Delete a prize tag. Removes tag assignment from prizes (sets tag_id to NULL)."""
    result = await db.execute(
        select(PrizeTag).where(
            PrizeTag.id == tag_id,
            PrizeTag.project_id == project_id
        )
    )
    tag = result.scalar_one_or_none()
    if not tag:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="タグが見つかりません"
        )

    # Nullify tag_id on prizes
    from app.models.gacha import GachaPrize
    prizes_result = await db.execute(
        select(GachaPrize).where(GachaPrize.tag_id == tag_id)
    )
    for prize in prizes_result.scalars().all():
        prize.tag_id = None

    await db.delete(tag)
    await db.commit()
    return True


async def ensure_default_tags(
    db: AsyncSession,
    project_id: int
) -> List[PrizeTag]:
    """Ensure default tags exist for a project. Called on project creation."""
    existing = await get_project_tags(db, project_id)
    if existing:
        return existing

    tags = []
    for tag_data in DEFAULT_TAGS:
        tag = PrizeTag(
            project_id=project_id,
            **tag_data
        )
        db.add(tag)
        tags.append(tag)

    await db.commit()
    for tag in tags:
        await db.refresh(tag)
    return tags
