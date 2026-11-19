"""Service for choice-type gacha pity grants."""
from datetime import datetime, timezone

from fastapi import HTTPException, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.file import File
from app.models.gacha import (
    GachaPityGrant,
    GachaPityGrantStatus,
    GachaPrize,
    GachaSet,
)


async def list_pending_pity_grants(
    db: AsyncSession, project_id: int
) -> list[GachaPityGrant]:
    result = await db.execute(
        select(GachaPityGrant)
        .join(GachaSet, GachaPityGrant.gacha_set_id == GachaSet.id)
        .where(
            GachaSet.project_id == project_id,
            GachaPityGrant.status == GachaPityGrantStatus.PENDING.value,
        )
        .order_by(GachaPityGrant.created_at.desc(), GachaPityGrant.id.desc())
    )
    return list(result.scalars().all())


async def choose_pity_grant(
    db: AsyncSession, project_id: int, grant_id: int, prize_id: int
) -> GachaPityGrant:
    grant = (
        await db.execute(
            select(GachaPityGrant)
            .join(GachaSet, GachaPityGrant.gacha_set_id == GachaSet.id)
            .where(
                GachaPityGrant.id == grant_id,
                GachaSet.project_id == project_id,
            )
            .with_for_update()
        )
    ).scalar_one_or_none()
    if grant is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="天井付与が見つかりません",
        )
    if grant.status != GachaPityGrantStatus.PENDING.value:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="この天井付与はすでに景品が選択されています",
        )

    file = (
        await db.execute(
            select(File)
            .join(GachaPrize, File.id == GachaPrize.file_id)
            .join(GachaSet, GachaPrize.gacha_set_id == GachaSet.id)
            .where(
                GachaPrize.id == prize_id,
                GachaPrize.is_lose.is_(False),
                GachaPrize.gacha_set_id == grant.gacha_set_id,
            )
            .with_for_update()
        )
    ).scalar_one_or_none()
    if file is None or (file.stock_quantity is not None and file.stock_quantity <= 0):
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="選択できない景品です",
        )

    grant.status = GachaPityGrantStatus.SELECTED.value
    grant.selected_prize_id = prize_id
    grant.selected_at = datetime.now(timezone.utc)
    if file.stock_quantity is not None:
        file.stock_quantity -= 1
    await db.commit()
    await db.refresh(grant)
    return grant
