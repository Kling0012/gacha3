"""プランの判定（2026-11-24 設計案 v13、m-ent）。

tier は 0（無料）・300・500。BILLING_ENABLED が false の設置では常に 0 で、
容量・Discord の枠・デザインの可否は今と 1 バイトも変わらない（k2・k7）。
"""
from datetime import datetime, timezone
from typing import Optional

from sqlalchemy import or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import settings
from app.models.billing import Entitlement
from app.models.user import User

TIERS = (0, 300, 500)


def billing_enabled() -> bool:
    return bool(settings.BILLING_ENABLED)


def _now(now: Optional[datetime]) -> datetime:
    return now or datetime.now(timezone.utc)


def _aware(dt: Optional[datetime]) -> Optional[datetime]:
    if dt is not None and dt.tzinfo is None:
        return dt.replace(tzinfo=timezone.utc)  # SQLite は naive で返す
    return dt


async def active_entitlements(db: AsyncSession, user_id: int, now: Optional[datetime] = None) -> list[Entitlement]:
    now = _now(now)
    rows = (await db.execute(
        select(Entitlement).where(
            Entitlement.user_id == user_id,
            Entitlement.starts_at <= now,
            or_(Entitlement.ends_at.is_(None), Entitlement.ends_at > now),
        )
    )).scalars().all()
    # SQLite の naive な日時でも比べ直す
    return [e for e in rows if _aware(e.starts_at) <= now and (e.ends_at is None or _aware(e.ends_at) > now)]


async def tier_of(db: AsyncSession, user: User, now: Optional[datetime] = None) -> int:
    if not billing_enabled() or user is None:
        return 0
    ents = await active_entitlements(db, user.id, now)
    return max([e.tier for e in ents if e.tier in TIERS] or [0])


def extra_bytes(tier: int) -> int:
    return {300: settings.PLAN_EXTRA_BYTES_300, 500: settings.PLAN_EXTRA_BYTES_500}.get(tier, 0)


def quota_for(base: Optional[int], tier: int) -> Optional[int]:
    """storage_quota_bytes（NULL は無制限のまま）＋ プランの追加分。"""
    if base is None:
        return None
    return base + extra_bytes(tier)


async def effective_quota(db: AsyncSession, user: User, now: Optional[datetime] = None) -> Optional[int]:
    return quota_for(user.storage_quota_bytes, await tier_of(db, user, now))


def slots_for(tier: int) -> Optional[int]:
    """有効にできる Discord のサーバーの数。BILLING_ENABLED が false なら None（上限なし＝今まで通り）。"""
    if not billing_enabled():
        return None
    return {300: settings.DISCORD_SLOTS_300, 500: settings.DISCORD_SLOTS_500}.get(tier, settings.DISCORD_SLOTS_FREE)


async def enabled_slots(db: AsyncSession, user: User, now: Optional[datetime] = None) -> Optional[int]:
    return slots_for(await tier_of(db, user, now))


def can_theme(tier: int) -> bool:
    return tier >= 300


def can_upload_design(tier: int) -> bool:
    return tier >= 500


def can_pick_tags(tier: int) -> bool:
    return tier >= 500


def ads_hidden(tier: int) -> bool:
    return tier >= 300


async def plan_summary(db: AsyncSession, user: User, now: Optional[datetime] = None) -> dict:
    tier = await tier_of(db, user, now)
    ents = await active_entitlements(db, user.id, now) if billing_enabled() else []
    ends = [_aware(e.ends_at) for e in ents if e.tier == tier and e.ends_at is not None]
    return {
        "billing": billing_enabled(),
        "tier": tier,
        "ends_at": max(ends).isoformat() if ends and len(ends) == len([e for e in ents if e.tier == tier]) else None,
        "quota_bytes": quota_for(user.storage_quota_bytes, tier),
        "discord_slots": slots_for(tier),
        "can_theme": can_theme(tier),
        "can_upload_design": can_upload_design(tier),
        "can_pick_tags": can_pick_tags(tier),
        "ads_hidden": ads_hidden(tier),
    }
