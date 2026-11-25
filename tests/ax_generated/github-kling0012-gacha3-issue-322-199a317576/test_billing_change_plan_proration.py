"""プラン変更時の日割り請求と、支払い失敗時の権利固定を確かめる。"""
from datetime import datetime, timedelta, timezone

import pytest

from app.config import settings
from app.models.billing import Subscription
from app.services import billing


def stripe_settings(monkeypatch):
    values = {
        "BILLING_ENABLED": True,
        "STRIPE_SECRET_KEY": "example-stripe-secret-key",
        "STRIPE_PRICE_300": "price-example-300",
        "STRIPE_PRICE_500": "price-example-500",
    }
    for key, value in values.items():
        monkeypatch.setattr(settings, key, value)


def subscription_body(subscription_id, customer_id, price_id, period_end, user_id):
    return {
        "id": subscription_id,
        "customer": customer_id,
        "status": "active",
        "cancel_at_period_end": False,
        "current_period_end": int(period_end.timestamp()),
        "metadata": {"user_id": str(user_id)},
        "items": {"data": [{"id": "item-example", "price": {"id": price_id}}]},
    }


async def add_subscription(db, user, tier):
    row = Subscription(
        user_id=user.id,
        provider="stripe",
        customer_id="cus-example",
        subscription_id="sub-example",
        price=f"price-example-{tier}",
        tier=tier,
        status="active",
        current_period_end=datetime.now(timezone.utc) + timedelta(days=20),
    )
    db.add(row)
    await db.commit()
    return row


async def test_change_plan_upgrade_requests_immediate_invoice(
    monkeypatch,
    db_session,
    test_user,
):
    stripe_settings(monkeypatch)
    await add_subscription(db_session, test_user, 300)
    period_end = datetime.now(timezone.utc) + timedelta(days=20)
    posts = []

    async def fake_call(method, path, data=None):
        if method == "GET" and path == "/subscriptions/sub-example":
            return subscription_body(
                "sub-example", "cus-example", "price-example-300", period_end, test_user.id
            )
        if method == "POST" and path == "/subscriptions/sub-example":
            posts.append(data)
            return subscription_body(
                "sub-example", "cus-example", "price-example-500", period_end, test_user.id
            )
        raise AssertionError(f"予期しない Stripe 呼び出し: {method} {path}")

    monkeypatch.setattr(billing, "call", fake_call)

    await billing.change_plan(db_session, test_user, 500)

    assert posts == [
        {
            "items": [{"id": "item-example", "price": "price-example-500"}],
            "proration_behavior": "always_invoice",
            "payment_behavior": "error_if_incomplete",
            "cancel_at_period_end": False,
        }
    ]


async def test_change_plan_downgrade_keeps_tier_until_period_end(
    monkeypatch,
    db_session,
    test_user,
):
    stripe_settings(monkeypatch)
    await add_subscription(db_session, test_user, 500)
    period_end = datetime.now(timezone.utc) + timedelta(days=20)
    posts = []

    async def fake_call(method, path, data=None):
        if method == "GET" and path == "/subscriptions/sub-example":
            return subscription_body(
                "sub-example", "cus-example", "price-example-500", period_end, test_user.id
            )
        if method == "POST" and path == "/subscriptions/sub-example":
            posts.append(data)
            return subscription_body(
                "sub-example", "cus-example", "price-example-300", period_end, test_user.id
            )
        raise AssertionError(f"予期しない Stripe 呼び出し: {method} {path}")

    monkeypatch.setattr(billing, "call", fake_call)

    row = await billing.change_plan(db_session, test_user, 300)

    assert posts == [
        {
            "items": [{"id": "item-example", "price": "price-example-300"}],
            "proration_behavior": "none",
            "cancel_at_period_end": False,
        }
    ]
    assert row.tier == 500
    assert row.pending_tier == 300


async def test_change_plan_failed_upgrade_payment_returns_error_without_upgrade(
    monkeypatch,
    client,
    db_session,
    test_user,
    test_user_token,
):
    stripe_settings(monkeypatch)
    before = await add_subscription(db_session, test_user, 300)
    period_end = before.current_period_end
    posts = []

    async def fake_call(method, path, data=None):
        if method == "GET" and path == "/subscriptions/sub-example":
            return subscription_body(
                "sub-example", "cus-example", "price-example-300", period_end, test_user.id
            )
        if method == "POST" and path == "/subscriptions/sub-example":
            posts.append(data)
            raise billing.StripeError("example payment failed")
        raise AssertionError(f"予期しない Stripe 呼び出し: {method} {path}")

    monkeypatch.setattr(billing, "call", fake_call)

    response = await client.post(
        "/api/billing/checkout",
        headers={"Authorization": f"Bearer {test_user_token}"},
        json={"tier": 500},
    )

    assert response.status_code == 502
    assert posts
    await db_session.refresh(before)
    assert before.tier == 300
    assert before.pending_tier is None
