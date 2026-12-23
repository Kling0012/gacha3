"""決済とつなぐ口（2026-11-24）。"""
from typing import Optional

from sqlalchemy.ext.asyncio import AsyncSession

from app.models.user import User


async def extend_subscription(
    db: AsyncSession,
    user: User,
    days: int,
    *,
    idempotency_key: Optional[str] = None,
    commit: bool = True,
) -> bool:
    """500 のサブスクの次の請求日を days 日後ろへ。できたら True（呼んだ側は権利の行で延ばさない）。"""
    from app.services import billing
    return await billing.extend(db, user, days, idempotency_key=idempotency_key, commit=commit)
