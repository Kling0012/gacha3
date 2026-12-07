"""Stripe の口（2026-11-24 段 10）。BILLING_ENABLED が false か鍵が無ければ全部 404。"""
import json

from fastapi import APIRouter, Depends, HTTPException, Request, status
from pydantic import BaseModel
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import settings
from app.database import get_db
from app.models.billing import BillingEvent
from app.models.user import User
from app.routers.auth import get_current_user
from app.services import billing, site_usage

router = APIRouter()


def _need() -> None:
    if not billing.configured():
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Not Found")


def _out(row) -> dict:
    if row is None:
        return {"tier": 0, "status": None, "current_period_end": None, "cancel_at_period_end": False, "pending_tier": None}
    return {"tier": row.tier or 0, "status": row.status, "cancel_at_period_end": bool(row.cancel_at_period_end),
            "current_period_end": row.current_period_end.isoformat() if row.current_period_end else None,
            "pending_tier": row.pending_tier}


class TierIn(BaseModel):
    tier: int


@router.get("/billing/subscription")
async def my_subscription(user: User = Depends(get_current_user), db: AsyncSession = Depends(get_db)):
    _need()
    return _out(await billing.sub_row(db, user.id))


@router.post("/billing/checkout")
async def checkout(data: TierIn, user: User = Depends(get_current_user), db: AsyncSession = Depends(get_db)):
    _need()
    if data.tier not in (300, 500):
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail="300 か 500")
    row = await billing.sub_row(db, user.id)
    try:
        if row is not None and row.status in billing.LIVE and row.subscription_id:
            return {"changed": True, "subscription": _out(await billing.change_plan(db, user, data.tier))}
        url = await billing.checkout_url(db, user, data.tier)
        await site_usage.add_view(db, site_usage.CHECKOUT)  # 申し込みの開始の数（#379）。Stripe は開始のイベントを送らない
        return {"url": url}
    except billing.StripeError as e:
        raise HTTPException(status_code=status.HTTP_502_BAD_GATEWAY, detail=f"お申し込みを開始できませんでした: {e}")


@router.post("/billing/portal")
async def portal(user: User = Depends(get_current_user), db: AsyncSession = Depends(get_db)):
    _need()
    try:
        return {"url": await billing.portal_url(db, user)}
    except billing.StripeError as e:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(e))


HANDLED = {"checkout.session.completed", "customer.subscription.created", "customer.subscription.updated",
           "customer.subscription.deleted", "invoice.paid", "invoice.payment_failed"}


@router.post("/billing/webhook")
async def webhook(request: Request, db: AsyncSession = Depends(get_db)):
    _need()
    payload = await request.body()
    if not settings.STRIPE_WEBHOOK_SECRET or not billing.verify_signature(
            payload, request.headers.get("Stripe-Signature", ""), settings.STRIPE_WEBHOOK_SECRET):
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="signature")
    ev = json.loads(payload)
    db.add(BillingEvent(event_id=ev["id"], type=ev.get("type", "")))
    try:
        await db.flush()
    except IntegrityError:
        await db.rollback()
        return {"received": True, "duplicate": True}
    try:
        typ, obj = ev.get("type"), (ev.get("data") or {}).get("object") or {}
        if typ not in HANDLED:
            await db.commit()
            return {"received": True}
        duplicate = False
        if typ.startswith("customer.subscription."):
            duplicate = await billing.record_duplicate_subscription(db, ev["id"], obj)
            fetched = await billing.call("GET", f"/subscriptions/{obj.get('id')}")
            await billing.sync(db, {**obj, **fetched})
        else:
            sid = obj.get("subscription")
            if sid:
                uid = obj.get("client_reference_id")
                if uid and await db.get(User, int(uid)) is None:
                    raise LookupError("webhook user not found")
                fetched = await billing.call("GET", f"/subscriptions/{sid}")
                await billing.sync(db, {**obj, **fetched}, int(uid) if uid else None)
        await db.commit()
    except Exception:
        await db.rollback()
        raise HTTPException(status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, detail="webhook processing failed")
    return {"received": True, **({"duplicate_subscription": True} if duplicate else {})}
