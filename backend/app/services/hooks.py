"""段どうしをつなぐ口（2026-11-24）。メール確認の時に招待の特典を付ける、など。"""
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.user import User


async def on_email_verified(db: AsyncSession, user: User) -> list:
    """メールアドレスを確かめた直後に呼ぶ。付けた物の一覧を返す（画面の「今すぐ使用」に使う）。"""
    from app.services import referrals
    return await referrals.grant_on_verify(db, user)
