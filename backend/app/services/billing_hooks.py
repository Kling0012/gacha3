"""決済とつなぐ口（2026-11-24）。中身は Stripe の段で書く。"""
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.user import User


async def extend_subscription(db: AsyncSession, user: User, days: int) -> bool:
    """500 のサブスクの次の請求日を days 日後ろへ。できたら True。決済の段が入るまでは False（呼んだ側が権利の行で延ばす）。"""
    return False
