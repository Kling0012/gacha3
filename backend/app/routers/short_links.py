"""短い受け取りリンク /s/{code} → 長いリンク（/dl/{dl_token}・/dl/all/{dl_token}）。

正しい code なら必ず行き先を返す（止まっている IP からでも、何度でも）。
回数制限は存在しない code（失敗）だけ。失敗が続いた IP には失敗を 429 で返す。
"""
import asyncio

from fastapi import APIRouter, Depends, HTTPException, Request, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.database import get_db
from app.middleware.rate_limit import record_short_link_failure, short_link_blocked
from app.models.listener import Listener
from app.models.target import Target
from app.services.guest_links import refuse_expired
from app.utils.short_code import PATTERN

router = APIRouter()


@router.get("/{code}")
async def resolve_short_link(code: str, request: Request, db: AsyncSession = Depends(get_db)):
    if PATTERN.match(code):
        target = await db.scalar(select(Target).where(Target.short_code == code))
        if target:
            refuse_expired(target)  # 期限の切れたゲストのリンクは 410（#389）
            return {"to": f"/dl/{target.dl_token}"}
        token = await db.scalar(select(Listener.dl_token).where(Listener.short_code == code, Listener.is_archived.is_(False)))
        if token:
            return {"to": f"/dl/all/{token}"}
    if await short_link_blocked(request):
        await asyncio.sleep(1)  # 総当たりを遅らせる
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail="リクエスト回数が多すぎます。しばらく待ってから再度お試しください。",
            headers={"Retry-After": "900"},
        )
    await record_short_link_failure(request)
    raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="このリンクは無効化されています")
