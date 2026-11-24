"""受け取りページの公開 API に足す欄（2026-11-24 有料化）: ads（広告を出すか）・theme（デザイン、段 9 で中身）。

足すだけ。配った古い受け取りページ・端末のローカルモードは知らない欄を読まない。
ads は配信者のプランで決まる（300 から広告非表示）。BILLING_ENABLED が false なら常に true（今まで通り。
実際に出るかは画面の配信コード VITE_AD_CLIENT で決まり、空の設置では出ない）。
"""
from typing import Optional

from sqlalchemy.ext.asyncio import AsyncSession

from app.models.user import User
from app.services.entitlements import ads_hidden, tier_of


async def page_extras(db: AsyncSession, streamer: Optional[User], project=None) -> dict:
    from app.services.design import theme_for
    tier = await tier_of(db, streamer) if streamer is not None else 0
    return {"ads": not ads_hidden(tier), "theme": await theme_for(db, streamer, project) if streamer is not None else None}
