"""Customer・Checkout・Webhook の二重作成を防ぐ試験。外部サービスは使わない。"""
import asyncio
import hashlib
import hmac
import json
import time

import pytest
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import async_sessionmaker

from app.config import Settings, settings
from app.models.billing import BillingEvent, Entitlement, Subscription
from app.services import billing


API_VERSION = "2026-11-25"
WEBHOOK_SECRET = "example-webhook-secret"


make_session = async_sessionmaker


def billing_settings(monkeypatch):
    values = {
        "BILLING_ENABLED": True,
        "STRIPE_SECRET_KEY": "example-secret-key",
        "STRIPE_WEBHOOK_SECRET": WEBHOOK_SECRET,
        "STRIPE_PRICE_300": "price-300",
        "STRIPE_PRICE_500": "price-500",
    }
    for key, value in values.items():
        monkeypatch.setattr(settings, key, value)
    if hasattr(settings, "STRIPE_API_VERSION"):
        monkeypatch.setattr(settings, "STRIPE_API_VERSION", API_VERSION)


def signature(body: bytes) -> str:
    timestamp = int(time.time())
    expected = hmac.new(
        WEBHOOK_SECRET.encode(), f"{timestamp}.".encode() + body, hashlib.sha256
    ).hexdigest()
    return f"t={timestamp},v1={expected}"


async def post_webhook(client, event_id, event):
    body = json.dumps(
        {
            "id": event_id,
            "type": "customer.subscription.created",
            "data": {"object": event},
        }
    ).encode()
    return await client.post(
        "/api/billing/webhook",
        content=body,
        headers={
            "Content-Type": "application/json",
            "Stripe-Signature": signature(body),
        },
    )


async def test_ensure_customer_concurrent_requests_creates_one_stripe_customer(
    monkeypatch, test_engine, db_session, test_user
):
    billing_settings(monkeypatch)
    calls = []

    async def fake_call(method, path, data=None):
        calls.append((method, path, data))
        await asyncio.sleep(0)
        return {"id": "cus-example-one"}

    monkeypatch.setattr(billing, "call", fake_call)

    first_session = make_session(test_engine)()
    second_session = make_session(test_engine)()
    async with first_session, second_session:
        results = await asyncio.gather(
            billing.ensure_customer(first_session, test_user),
            billing.ensure_customer(second_session, test_user),
            return_exceptions=True,
        )

    customer_calls = [call for call in calls if call[1] == "/customers"]
    assert len(customer_calls) == 1
    rows = (
        await db_session.execute(
            select(Subscription).where(Subscription.user_id == test_user.id)
        )
    ).scalars().all()
    assert len(rows) == 1
    assert rows[0].customer_id == "cus-example-one"
    assert not [result for result in results if isinstance(result, Exception)]


def test_stripe_api_version_is_pinned_by_configuration():
    assert "STRIPE_API_VERSION" in Settings.model_fields


async def test_stripe_post_requests_include_idempotency_and_configured_version(
    monkeypatch, db_session, test_user
):
    billing_settings(monkeypatch)
    requests = []

    async def fake_request(method, path, data=None, **kwargs):
        requests.append(
            {"method": method, "path": path, "headers": kwargs.get("headers")}
        )
        if path == "/customers":
            return 200, {"id": "cus-example-one"}
        if path == "/checkout/sessions":
            return 200, {"url": "https://checkout.example.com/example-session"}
        if path == "/billing_portal/sessions":
            return 200, {"url": "https://billing.example.com/example-portal"}
        return 404, {}

    monkeypatch.setattr(billing, "_request", fake_request)

    await billing.ensure_customer(db_session, test_user)
    await billing.checkout_url(db_session, test_user, 500)
    await billing.portal_url(db_session, test_user)

    posts = [request for request in requests if request["method"] == "POST"]
    assert [request["path"] for request in posts] == [
        "/customers",
        "/checkout/sessions",
        "/billing_portal/sessions",
    ]
    for request in posts:
        assert request["headers"]["Idempotency-Key"]
        assert request["headers"]["Stripe-Version"] == API_VERSION


async def test_repeated_checkout_within_time_window_reuses_idempotency_key(
    monkeypatch, db_session, test_user
):
    billing_settings(monkeypatch)
    monkeypatch.setattr(billing.time, "time", lambda: 1760000000)
    requests = []

    async def fake_request(method, path, data=None, **kwargs):
        requests.append(kwargs.get("headers"))
        if path == "/customers":
            return 200, {"id": "cus-example-one"}
        return 200, {"url": "https://checkout.example.com/example-session"}

    monkeypatch.setattr(billing, "_request", fake_request)
    await billing.ensure_customer(db_session, test_user)
    await billing.checkout_url(db_session, test_user, 500)
    await billing.checkout_url(db_session, test_user, 500)

    checkout_keys = [headers["Idempotency-Key"] for headers in requests[-2:]]
    assert checkout_keys[0]
    assert checkout_keys[0] == checkout_keys[1]


async def test_second_subscription_webhook_keeps_one_entitlement(
    monkeypatch, client, db_session, test_user
):
    billing_settings(monkeypatch)

    async def fake_request(method, path, data=None, **kwargs):
        return 200, {}

    monkeypatch.setattr(billing, "_request", fake_request)

    def subscription(subscription_id, event_id, period_end):
        return {
            "id": subscription_id,
            "event_id": event_id,
            "customer": "cus-example-one",
            "status": "active",
            "cancel_at_period_end": False,
            "current_period_end": period_end,
            "metadata": {"user_id": str(test_user.id)},
            "items": {"data": [{"id": "si-example", "price": {"id": "price-500"}}]},
        }

    first = subscription("sub-example-first", "evt-example-first", 1760000000)
    second = subscription("sub-example-second", "evt-example-second", 1760003600)
    for event in (first, second):
        response = await post_webhook(client, event["event_id"], event)
        assert response.status_code == 200

    entitlements = (
        await db_session.execute(
            select(Entitlement).where(Entitlement.user_id == test_user.id)
        )
    ).scalars().all()
    assert len(entitlements) == 1
    assert entitlements[0].ref_id == "sub-example-second"

    subscription_row = (
        await db_session.execute(
            select(Subscription).where(Subscription.user_id == test_user.id)
        )
    ).scalars().one()
    assert subscription_row.subscription_id == "sub-example-second"
    assert subscription_row.status == "active"
    assert subscription_row.cancel_at_period_end is False

    events = (
        await db_session.execute(select(BillingEvent).where(BillingEvent.type == "customer.subscription.created"))
    ).scalars().all()
    assert {event.event_id for event in events} == {"evt-example-first", "evt-example-second"}


async def test_subscription_user_id_unique_constraint_blocks_second_row(
    db_session, test_user
):
    user_id = test_user.id
    db_session.add(Subscription(user_id=user_id, provider="stripe"))
    await db_session.commit()
    db_session.add(Subscription(user_id=user_id, provider="stripe"))
    with pytest.raises(IntegrityError):
        await db_session.commit()
    await db_session.rollback()

    count = (
        await db_session.execute(
            select(func.count())
            .select_from(Subscription)
            .where(Subscription.user_id == user_id)
        )
    ).scalar_one()
    assert count == 1
