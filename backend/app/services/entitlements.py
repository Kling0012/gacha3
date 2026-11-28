"""プランの判定（2026-11-24 設計案 v13、m-ent）。

tier は 0（無料）・300・500。BILLING_ENABLED が false の設置では常に 0 で、
Discord の枠・デザインの可否は今と変わらない（k7）。
容量は 2026-11-28 からプランごとの合計（無料 1GB・300 は 3GB・500 は 5GB）。フラグが無い設置は無料の 1GB。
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


def plan_quota_bytes(tier: int) -> int:
    """プランの合計の容量。無料（tier 0）は DEFAULT_STORAGE_QUOTA_BYTES。"""
    return {300: settings.PLAN_QUOTA_BYTES_300, 500: settings.PLAN_QUOTA_BYTES_500}.get(tier, settings.DEFAULT_STORAGE_QUOTA_BYTES)


def quota_for(base: Optional[int], tier: int) -> Optional[int]:
    """容量の上限。storage_quota_bytes が NULL の人は無制限のまま。
    それ以外はプランの合計と storage_quota_bytes（登録時の値・サイト管理で個別に広げた値）の大きい方。
    昔の登録で 100MB が書かれた人も、書き換えずに今のプランの合計になる。"""
    if base is None:
        return None
    return max(base, plan_quota_bytes(tier))


async def tiers_of(db: AsyncSession, user_ids: list[int], now: Optional[datetime] = None) -> dict[int, int]:
    """何人分かの tier を 1 回の問い合わせでまとめて引く（サイト管理の一覧用）。"""
    if not billing_enabled() or not user_ids:
        return {u: 0 for u in user_ids}
    now = _now(now)
    rows = (await db.execute(
        select(Entitlement).where(
            Entitlement.user_id.in_(user_ids),
            Entitlement.starts_at <= now,
            or_(Entitlement.ends_at.is_(None), Entitlement.ends_at > now),
        )
    )).scalars().all()
    out = {u: 0 for u in user_ids}
    for e in rows:
        if e.tier in TIERS and _aware(e.starts_at) <= now and (e.ends_at is None or _aware(e.ends_at) > now):
            out[e.user_id] = max(out[e.user_id], e.tier)
    return out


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
