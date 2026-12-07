"""ページの表示を数える口（#379）。ログインの有無を問わず、本文なし。誰が見たかは受け取らない・持たない。"""
from fastapi import APIRouter, Depends, Response, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.database import get_db
from app.services import site_usage
from app.services.entitlements import billing_enabled

router = APIRouter()


@router.post("/metrics/plan-view", status_code=status.HTTP_204_NO_CONTENT)
async def plan_view(db: AsyncSession = Depends(get_db)):
    if billing_enabled():
        await site_usage.add_view(db, site_usage.PLAN)
    return Response(status_code=status.HTTP_204_NO_CONTENT)
