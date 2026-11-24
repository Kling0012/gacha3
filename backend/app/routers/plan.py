"""使える機能の一覧と、自分のプラン（2026-11-24 設計案 v13）。

GET /api/features は誰でも読める。画面はこれを見て、鍵・フラグの無い機能を出さない
（BILLING_ENABLED が false なら billing は false で、今と同じ見た目になる）。
"""
from fastapi import APIRouter, Depends
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import settings
from app.database import get_db
from app.models.user import User
from app.routers.auth import get_current_user
from app.services.entitlements import plan_summary

router = APIRouter()


def oauth_providers() -> dict:
    return {
        "google": bool(settings.GOOGLE_CLIENT_ID and settings.GOOGLE_CLIENT_SECRET),
        "discord": bool(settings.DISCORD_LOGIN_ENABLED and settings.DISCORD_CLIENT_ID and settings.DISCORD_CLIENT_SECRET),
        "x": bool(settings.X_CLIENT_ID and settings.X_CLIENT_SECRET),
    }


def features() -> dict:
    return {
        "billing": bool(settings.BILLING_ENABLED),
        "checkout": bool(settings.BILLING_ENABLED and settings.STRIPE_SECRET_KEY
                         and settings.STRIPE_PRICE_300 and settings.STRIPE_PRICE_500),
        "passkey": bool(settings.WEBAUTHN_RP_ID),
        "oauth": oauth_providers(),
        "x_login_paused": bool(settings.X_LOGIN_PAUSED),
        "invite_code_max_uses": settings.INVITE_CODE_MAX_USES,
    }


@router.get("/features")
async def get_features():
    return features()


@router.get("/me/plan")
async def get_my_plan(current_user: User = Depends(get_current_user), db: AsyncSession = Depends(get_db)):
    return await plan_summary(db, current_user)
