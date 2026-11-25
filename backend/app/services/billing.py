"""Stripe のサブスク（2026-11-24 設計案 v13、段 10）。SDK は使わず httpx で（要求は _request の 1 か所、試験で差し替える）。

- 月払いだけ。300 と 500 の 2 つの価格（STRIPE_PRICE_300・STRIPE_PRICE_500）。
- 上げる（300→500）はすぐ・差額は Stripe の日割り（proration_behavior=create_prorations）。
- 下げる（500→300）は期間の終わり: Stripe の価格は proration なしで替え、こちらの権利は今の期間の終わりまで 500 のまま（pending_tier）。
- 解約・期限切れでファイルは消さない（tier_of が 0 になって新しいアップロードと有料機能が止まるだけ）。
- 権利（entitlements の source=subscription）は Webhook のたびに作り直す。ends_at は期間の終わり＋猶予（更新の Webhook の遅れ）。
"""
import asyncio
import hashlib
import inspect
import hmac
import time
from datetime import datetime, timedelta, timezone
from typing import Optional

import httpx
from sqlalchemy import delete, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import settings
from app.models.billing import DuplicateSubscription, Entitlement, Subscription
from app.models.user import User

GRACE = timedelta(days=2)
LIVE = {"active", "trialing", "past_due"}
_customer_creation_locks: dict[int, asyncio.Lock] = {}
IDEMPOTENCY_WINDOW = 600


def configured() -> bool:
    return bool(settings.BILLING_ENABLED and settings.STRIPE_SECRET_KEY and settings.STRIPE_PRICE_300 and settings.STRIPE_PRICE_500)


def price_of(tier: int) -> str:
    return {300: settings.STRIPE_PRICE_300, 500: settings.STRIPE_PRICE_500}[tier]


def tier_of_price(price: Optional[str]) -> int:
    return {settings.STRIPE_PRICE_300: 300, settings.STRIPE_PRICE_500: 500}.get(price or "", 0)


def _flat(data: dict, prefix: str = "") -> list[tuple[str, str]]:
    """Stripe のフォーム形（a[b][0][c]=v）に。"""
    out = []
    for k, v in data.items():
        key = f"{prefix}[{k}]" if prefix else str(k)
        if isinstance(v, dict):
            out += _flat(v, key)
        elif isinstance(v, list):
            for i, x in enumerate(v):
                out += _flat(x, f"{key}[{i}]") if isinstance(x, dict) else [(f"{key}[{i}]", str(x))]
        elif v is not None:
            out.append((key, "true" if v is True else "false" if v is False else str(v)))
    return out


def _idempotency_key(*parts: object) -> str:
    value = "\0".join(str(part) for part in parts)
    return hashlib.sha256(value.encode()).hexdigest()


def _create_idempotency_key(path: str, data: dict) -> str:
    if path == "/customers":
        return _idempotency_key("stripe-customer", (data.get("metadata") or {}).get("user_id"))
    window = int(time.time()) // IDEMPOTENCY_WINDOW
    if path == "/checkout/sessions":
        return _idempotency_key("stripe-checkout", data.get("client_reference_id"), data.get("customer"),
                                (data.get("line_items") or [{}])[0].get("price"), window)
    if path == "/billing_portal/sessions":
        return _idempotency_key("stripe-portal", data.get("customer"), window)
    return _idempotency_key("stripe-create", path, _flat(data), window)


_transport = None  # 試験で httpx.MockTransport を入れる


async def _request(method: str, path: str, data: Optional[dict] = None,
                   headers: Optional[dict] = None) -> tuple[int, dict]:
    from urllib.parse import urlencode
    body = urlencode(_flat(data or {})) if method != "GET" else None
    headers = dict(headers or {})
    if settings.STRIPE_API_VERSION:
        headers.setdefault("Stripe-Version", settings.STRIPE_API_VERSION)
    if body is not None:
        headers.setdefault("Content-Type", "application/x-www-form-urlencoded")
    async with httpx.AsyncClient(timeout=15, transport=_transport) as c:
        r = await c.request(method, settings.STRIPE_API_BASE.rstrip("/") + path, content=body,
                            headers=headers or None,
                            auth=(settings.STRIPE_SECRET_KEY, ""))
        try:
            return r.status_code, r.json()
        except Exception:
            return r.status_code, {}


class StripeError(Exception):
    pass


async def call(method: str, path: str, data: Optional[dict] = None) -> dict:
    headers = None
    if method == "POST":
        headers = {"Idempotency-Key": _create_idempotency_key(path, data or {})}
        if settings.STRIPE_API_VERSION:
            headers["Stripe-Version"] = settings.STRIPE_API_VERSION
    request_kwargs = {}
    parameters = inspect.signature(_request).parameters
    if "headers" in parameters or any(parameter.kind is inspect.Parameter.VAR_KEYWORD for parameter in parameters.values()):
        request_kwargs["headers"] = headers
    st, body = await _request(method, path, data, **request_kwargs)
    if st >= 400:
        raise StripeError(((body or {}).get("error") or {}).get("message") or f"stripe {st}")
    return body


def verify_signature(payload: bytes, header: str, secret: str, tolerance: int = 300, now: Optional[int] = None) -> bool:
    try:
        parts = dict(p.split("=", 1) for p in header.split(",") if "=" in p)
        sigs = [p.split("=", 1)[1] for p in header.split(",") if p.startswith("v1=")]
        t = int(parts["t"])
    except Exception:
        return False
    if abs((now or int(time.time())) - t) > tolerance:
        return False
    expected = hmac.new(secret.encode(), f"{t}.".encode() + payload, hashlib.sha256).hexdigest()
    return any(hmac.compare_digest(expected, s) for s in sigs)


async def sub_row(db: AsyncSession, user_id: int) -> Optional[Subscription]:
    return (await db.execute(select(Subscription).where(Subscription.user_id == user_id))).scalars().first()


async def ensure_customer(db: AsyncSession, user: User) -> Subscription:
    lock = _customer_creation_locks.setdefault(user.id, asyncio.Lock())
    async with lock:
        await db.execute(select(User).where(User.id == user.id).with_for_update())
        row = await sub_row(db, user.id)
        if row is None:
            row = Subscription(user_id=user.id, provider="stripe")
            db.add(row)
        if not row.customer_id:
            c = await call("POST", "/customers", {"email": user.email, "metadata": {"user_id": user.id}})
            row.customer_id = c["id"]
        await db.commit()
        return row


def _ts(v) -> Optional[datetime]:
    return datetime.fromtimestamp(int(v), tz=timezone.utc) if v else None


def _period_end(sub: dict) -> Optional[datetime]:
    item = ((sub.get("items") or {}).get("data") or [{}])[0]
    return _ts(sub.get("current_period_end") or item.get("current_period_end"))


def _price(sub: dict) -> Optional[str]:
    item = ((sub.get("items") or {}).get("data") or [{}])[0]
    return (item.get("price") or {}).get("id")


async def sync(db: AsyncSession, sub: dict, user_id: Optional[int] = None,
               event_id: Optional[str] = None) -> Optional[Subscription]:
    """Stripe の subscription の形からこちらの行と権利を作り直す。"""
    row = (await db.execute(select(Subscription).where(Subscription.customer_id == sub.get("customer")))).scalars().first()
    if row is None:
        uid = user_id or int(((sub.get("metadata") or {}).get("user_id")) or 0)
        if not uid:
            return None
        row = await sub_row(db, uid) or Subscription(user_id=uid, provider="stripe")
        row.customer_id = sub.get("customer")
        db.add(row)
    elif (row.subscription_id and row.subscription_id != sub.get("id") and
          row.status in LIVE and sub.get("status") in LIVE):
        db.add(DuplicateSubscription(
            event_id=event_id,
            user_id=row.user_id,
            customer_id=row.customer_id,
            extra_subscription_id=sub["id"],
            payload=sub,
        ))
    end = _period_end(sub)
    price_tier = tier_of_price(_price(sub))
    old_end = row.current_period_end.replace(tzinfo=timezone.utc) if row.current_period_end and row.current_period_end.tzinfo is None else row.current_period_end
    same_period = old_end is not None and end is not None and abs((old_end - end).total_seconds()) < 60
    if row.tier and price_tier and price_tier < row.tier and same_period and row.status in LIVE:
        row.pending_tier = price_tier  # 下げは期間の終わりから（今の期間は払った分のまま）
    else:
        row.tier, row.pending_tier = price_tier or row.tier, None
    row.subscription_id = sub.get("id")
    row.price = _price(sub)
    row.status = sub.get("status")
    row.current_period_end = end
    row.cancel_at_period_end = bool(sub.get("cancel_at_period_end"))
    await db.flush()
    await db.execute(delete(Entitlement).where(Entitlement.user_id == row.user_id, Entitlement.source == "subscription"))
    now = datetime.now(timezone.utc)
    if row.status in LIVE and row.tier and end:
        db.add(Entitlement(user_id=row.user_id, tier=row.tier, source="subscription", starts_at=now - timedelta(minutes=1),
                           ends_at=end if row.pending_tier else end + GRACE, ref_id=row.subscription_id))
        if row.pending_tier and not row.cancel_at_period_end:
            db.add(Entitlement(user_id=row.user_id, tier=row.pending_tier, source="subscription", starts_at=end,
                               ends_at=end + GRACE, ref_id=row.subscription_id))
    await db.commit()
    return row


async def checkout_url(db: AsyncSession, user: User, tier: int) -> str:
    row = await ensure_customer(db, user)
    base = (settings.OAUTH_REDIRECT_BASE or settings.FRONTEND_URL).rstrip("/")
    s = await call("POST", "/checkout/sessions", {
        "mode": "subscription", "customer": row.customer_id, "client_reference_id": user.id,
        "line_items": [{"price": price_of(tier), "quantity": 1}],
        "subscription_data": {"metadata": {"user_id": user.id}},
        "success_url": f"{base}/plan?checkout=done", "cancel_url": f"{base}/plan?checkout=cancel",
        "locale": "ja",
    })
    return s["url"]


async def change_plan(db: AsyncSession, user: User, tier: int) -> Subscription:
    row = await sub_row(db, user.id)
    if row is None or not row.subscription_id or row.status not in LIVE:
        raise StripeError("変更できるお申し込みがありません")
    sub = await call("GET", f"/subscriptions/{row.subscription_id}")
    item = sub["items"]["data"][0]["id"]
    up = tier > (row.tier or 0)
    sub = await call("POST", f"/subscriptions/{row.subscription_id}", {
        "items": [{"id": item, "price": price_of(tier)}],
        "proration_behavior": "create_prorations" if up else "none",
        "cancel_at_period_end": False,
    })
    return await sync(db, sub, user.id)


async def portal_url(db: AsyncSession, user: User) -> str:
    row = await sub_row(db, user.id)
    if row is None or not row.customer_id:
        raise StripeError("お支払いの情報がありません")
    base = (settings.OAUTH_REDIRECT_BASE or settings.FRONTEND_URL).rstrip("/")
    return (await call("POST", "/billing_portal/sessions", {"customer": row.customer_id, "return_url": f"{base}/plan"}))["url"]


async def extend(db: AsyncSession, user: User, days: int) -> bool:
    """チケット: 500 のサブスクの次の請求日を days 日後ろへ（trial_end、proration なし）。"""
    if not configured():
        return False
    row = await sub_row(db, user.id)
    if row is None or row.tier != 500 or row.status not in LIVE or not row.current_period_end or not row.subscription_id:
        return False
    end = row.current_period_end if row.current_period_end.tzinfo else row.current_period_end.replace(tzinfo=timezone.utc)
    try:
        sub = await call("POST", f"/subscriptions/{row.subscription_id}", {
            "trial_end": int((end + timedelta(days=days)).timestamp()), "proration_behavior": "none"})
    except StripeError:
        return False
    await sync(db, sub, user.id)
    return True
