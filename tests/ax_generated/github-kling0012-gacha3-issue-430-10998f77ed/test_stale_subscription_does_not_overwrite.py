"""古い・重複した Stripe の契約通知が、今の有効な契約と権利を消さないことを確かめる。

依頼の受け入れ例:
- 同じ customer で sub_B（500・active）の通知の後に、sub_A の
  customer.subscription.deleted が来ても tier_of == 500 のまま。
- 1 つの契約の今の動き（今の契約の deleted は権利を消す）は変えない。
"""

import hashlib
import hmac
import json
import time
from datetime import datetime, timedelta, timezone

import pytest
from sqlalchemy import select

from app.config import settings
from app.models.billing import Entitlement, Subscription
from app.services import billing
from app.services import entitlements as ent


WEBHOOK_SECRET = "example-whsec"
CUSTOMER_ID = "example-customer"


class FakeStripe:
    """Stripe の GET /subscriptions/{id} だけを返す偽物。外部には触れない。"""

    def __init__(self):
        self.subscriptions = {}
        self.calls = []

    def put(self, subscription):
        self.subscriptions[subscription["id"]] = subscription
        return subscription

    async def request(self, method, path, data=None):
        self.calls.append((method, path, data))
        if method == "GET" and path.startswith("/subscriptions/"):
            subscription = self.subscriptions.get(path.removeprefix("/subscriptions/"))
            if subscription is None:
                return 404, {"error": {"message": "example subscription not found"}}
            return 200, subscription
        return 404, {"error": {"message": "example unexpected path"}}


def period_end_in(days):
    return (datetime.now(timezone.utc) + timedelta(days=days)).replace(microsecond=0)


def subscription_object(subscription_id, price_id, period_end, *, user_id, status="active"):
    return {
        "id": subscription_id,
        "customer": CUSTOMER_ID,
        "status": status,
        "cancel_at_period_end": False,
        "current_period_end": int(period_end.timestamp()),
        "metadata": {"user_id": str(user_id)},
        "items": {"data": [{"id": "example-item", "price": {"id": price_id}}]},
    }


def signature(body):
    timestamp = int(time.time())
    digest = hmac.new(
        WEBHOOK_SECRET.encode(),
        f"{timestamp}.".encode() + body,
        hashlib.sha256,
    ).hexdigest()
    return f"t={timestamp},v1={digest}"


async def send_webhook(client, event):
    body = json.dumps(event).encode()
    response = await client.post(
        "/api/billing/webhook",
        content=body,
        headers={"Stripe-Signature": signature(body), "Content-Type": "application/json"},
    )
    assert response.status_code == 200
    return response


def event(event_id, event_type, subscription):
    return {
        "id": event_id,
        "type": event_type,
        "data": {"object": subscription},
    }


@pytest.fixture
def stripe(monkeypatch):
    values = {
        "BILLING_ENABLED": True,
        "STRIPE_SECRET_KEY": "example-secret-key",
        "STRIPE_WEBHOOK_SECRET": WEBHOOK_SECRET,
        "STRIPE_PRICE_300": "example-price-300",
        "STRIPE_PRICE_500": "example-price-500",
    }
    for key, value in values.items():
        monkeypatch.setattr(settings, key, value)
    fake = FakeStripe()
    monkeypatch.setattr(billing, "_request", fake.request)
    return fake


async def subscription_row(db_session):
    return (
        await db_session.execute(
            select(Subscription).where(Subscription.customer_id == CUSTOMER_ID)
        )
    ).scalars().first()


async def entitlement_rows(db_session, user_id):
    return (
        await db_session.execute(
            select(Entitlement)
            .where(Entitlement.user_id == user_id)
            .order_by(Entitlement.id)
        )
    ).scalars().all()


async def test_stale_deleted_from_other_subscription_keeps_paid_tier(
    client,
    test_user,
    db_session,
    stripe,
):
    """sub_A が有効な状態から sub_B（500）へ移った後、sub_A の deleted で 500 を失わない。"""
    period_end = period_end_in(20)
    sub_a = stripe.put(
        subscription_object("example-sub-a", "example-price-300", period_end, user_id=test_user.id)
    )
    sub_b = stripe.put(
        subscription_object("example-sub-b", "example-price-500", period_end, user_id=test_user.id)
    )

    await send_webhook(client, event("example-event-a-active", "customer.subscription.created", sub_a))
    await send_webhook(client, event("example-event-b-active", "customer.subscription.created", sub_b))

    sub_a["status"] = "canceled"
    await send_webhook(client, event("example-event-a-deleted", "customer.subscription.deleted", sub_a))

    assert await ent.tier_of(db_session, test_user) == 500


async def test_redelivered_deleted_after_resubscribe_keeps_paid_tier(
    client,
    test_user,
    db_session,
    stripe,
):
    """前の契約の deleted が契約し直した後に再送されても、今の 500 を失わない。"""
    period_end = period_end_in(20)
    sub_a = stripe.put(
        subscription_object("example-sub-a", "example-price-300", period_end, user_id=test_user.id)
    )
    sub_b = stripe.put(
        subscription_object("example-sub-b", "example-price-500", period_end, user_id=test_user.id)
    )

    await send_webhook(client, event("example-event-a-active", "customer.subscription.created", sub_a))
    sub_a["status"] = "canceled"
    await send_webhook(client, event("example-event-a-deleted", "customer.subscription.deleted", sub_a))
    await send_webhook(client, event("example-event-b-active", "customer.subscription.created", sub_b))

    await send_webhook(client, event("example-event-a-deleted-again", "customer.subscription.deleted", sub_a))

    assert await ent.tier_of(db_session, test_user) == 500


async def test_stale_deleted_does_not_overwrite_subscription_row(
    client,
    test_user,
    db_session,
    stripe,
):
    """別の契約の deleted では、今の契約の行を書き換えない（してはいけないこと）。"""
    period_end = period_end_in(20)
    sub_a = stripe.put(
        subscription_object("example-sub-a", "example-price-300", period_end, user_id=test_user.id)
    )
    sub_b = stripe.put(
        subscription_object("example-sub-b", "example-price-500", period_end, user_id=test_user.id)
    )

    await send_webhook(client, event("example-event-a-active", "customer.subscription.created", sub_a))
    await send_webhook(client, event("example-event-b-active", "customer.subscription.created", sub_b))
    sub_a["status"] = "canceled"
    await send_webhook(client, event("example-event-a-deleted", "customer.subscription.deleted", sub_a))

    row = await subscription_row(db_session)
    assert row.subscription_id == "example-sub-b"
    assert row.status == "active"
    assert row.tier == 500
    assert row.price == "example-price-500"
    assert row.current_period_end.replace(tzinfo=timezone.utc) == period_end


async def test_stale_deleted_keeps_existing_entitlements(
    client,
    test_user,
    db_session,
    stripe,
):
    """別の契約の deleted では、今の契約の権利を作り直さずに残す。"""
    period_end = period_end_in(20)
    sub_a = stripe.put(
        subscription_object("example-sub-a", "example-price-300", period_end, user_id=test_user.id)
    )
    sub_b = stripe.put(
        subscription_object("example-sub-b", "example-price-500", period_end, user_id=test_user.id)
    )

    await send_webhook(client, event("example-event-a-active", "customer.subscription.created", sub_a))
    await send_webhook(client, event("example-event-b-active", "customer.subscription.created", sub_b))
    before = await entitlement_rows(db_session, test_user.id)

    sub_a["status"] = "canceled"
    await send_webhook(client, event("example-event-a-deleted", "customer.subscription.deleted", sub_a))

    after = await entitlement_rows(db_session, test_user.id)
    assert [(e.id, e.tier, e.ref_id) for e in after] == [(e.id, e.tier, e.ref_id) for e in before]
    assert [e.ref_id for e in after] == ["example-sub-b"]


async def test_deleting_current_subscription_still_clears_tier(
    client,
    test_user,
    db_session,
    stripe,
):
    """今の契約の deleted は今まで通り権利を消す（境界: 守りを広げすぎない）。"""
    period_end = period_end_in(20)
    sub_b = stripe.put(
        subscription_object("example-sub-b", "example-price-500", period_end, user_id=test_user.id)
    )

    await send_webhook(client, event("example-event-b-active", "customer.subscription.created", sub_b))
    sub_b["status"] = "canceled"
    await send_webhook(client, event("example-event-b-deleted", "customer.subscription.deleted", sub_b))

    assert await ent.tier_of(db_session, test_user) == 0


async def test_renewal_of_current_subscription_still_updates_period_end(
    client,
    test_user,
    db_session,
    stripe,
):
    """今の契約の更新の通知は今まで通り反映する（境界: 古い通知だけを飛ばす）。"""
    first_end = period_end_in(5)
    renewed_end = first_end + timedelta(days=30)
    sub_b = stripe.put(
        subscription_object("example-sub-b", "example-price-500", first_end, user_id=test_user.id)
    )

    await send_webhook(client, event("example-event-b-active", "customer.subscription.created", sub_b))
    sub_b["current_period_end"] = int(renewed_end.timestamp())
    await send_webhook(client, event("example-event-b-renewed", "customer.subscription.updated", sub_b))

    row = await subscription_row(db_session)
    assert row.subscription_id == "example-sub-b"
    assert row.current_period_end.replace(tzinfo=timezone.utc) == renewed_end
    assert await ent.tier_of(db_session, test_user) == 500
