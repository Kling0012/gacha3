import hashlib
import hmac
import json
import time
from datetime import datetime, timedelta, timezone

import pytest
from httpx import ASGITransport, AsyncClient
from sqlalchemy import select

from app.config import settings
from app.main import app
from app.models.billing import BillingEvent
from app.services import billing
from app.services import entitlements as entitlements_service


WEBHOOK_SECRET = "example-whsec"


class FakeStripe:
    def __init__(self, subscriptions, failures=None):
        self.subscriptions = subscriptions
        self.failures = list(failures or [])
        self.calls = []

    async def request(self, method, path, data=None):
        self.calls.append((method, path, data))
        if self.failures and path in self.failures:
            self.failures.remove(path)
            raise billing.StripeError("example stripe unavailable")
        subscription = self.subscriptions.get(path.removeprefix("/subscriptions/"))
        if subscription is None:
            return 404, {"error": {"message": "example subscription not found"}}
        return 200, subscription


def subscription(subscription_id, customer_id, price_id, period_end, *, user_id, status="active"):
    return {
        "id": subscription_id,
        "customer": customer_id,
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
    return await client.post(
        "/api/billing/webhook",
        content=body,
        headers={"Stripe-Signature": signature(body), "Content-Type": "application/json"},
    )


async def send_webhook_allowing_server_error(client, event):
    body = json.dumps(event).encode()
    transport = ASGITransport(app=app, raise_app_exceptions=False)
    async with AsyncClient(transport=transport, base_url="http://example") as request_client:
        return await request_client.post(
            "/api/billing/webhook",
            content=body,
            headers={"Stripe-Signature": signature(body), "Content-Type": "application/json"},
        )


async def get_subscription(client, token):
    response = await client.get(
        "/api/billing/subscription",
        headers={"Authorization": f"Bearer {token}"},
    )
    assert response.status_code == 200
    return response.json()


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
    return None


@pytest.fixture
def stripe_with_subscriptions(monkeypatch, stripe):
    def factory(subscriptions, failures=None):
        fake = FakeStripe(subscriptions, failures)
        monkeypatch.setattr(billing, "_request", fake.request)
        return fake

    return factory


async def test_failed_subscription_fetch_rolls_back_event_and_retry_processes(
    client,
    test_user,
    db_session,
    stripe_with_subscriptions,
):
    period_end = datetime.now(timezone.utc) + timedelta(days=30)
    subscriptions = {
        "example-subscription": subscription(
            "example-subscription",
            "example-customer",
            "example-price-500",
            period_end,
            user_id=test_user.id,
        )
    }
    fake = stripe_with_subscriptions(
        subscriptions,
        failures=["/subscriptions/example-subscription"],
    )
    event = {
        "id": "example-event-fetch-failure",
        "type": "invoice.paid",
        "data": {
            "object": {
                "subscription": "example-subscription",
                "client_reference_id": str(test_user.id),
            }
        },
    }

    first = await send_webhook_allowing_server_error(client, event)
    assert first.status_code >= 500

    await db_session.rollback()
    recorded = await db_session.execute(
        select(BillingEvent).where(BillingEvent.event_id == event["id"])
    )
    assert recorded.scalar_one_or_none() is None

    retry = await send_webhook(client, event)
    assert retry.status_code == 200
    assert await entitlements_service.tier_of(db_session, test_user) == 500
    assert fake.calls.count(("GET", "/subscriptions/example-subscription", None)) == 2


async def test_stale_subscription_update_keeps_latest_deleted_state(
    client,
    test_user,
    test_user_token,
    db_session,
    stripe_with_subscriptions,
):
    period_end = datetime.now(timezone.utc) + timedelta(days=30)
    active = subscription(
        "example-subscription",
        "example-customer",
        "example-price-500",
        period_end,
        user_id=test_user.id,
    )
    deleted = dict(active, status="canceled", cancel_at_period_end=True)
    fake = stripe_with_subscriptions({"example-subscription": deleted})

    created = {
        "id": "example-event-created",
        "type": "customer.subscription.created",
        "data": {"object": active},
    }
    deleted_event = {
        "id": "example-event-deleted",
        "type": "customer.subscription.deleted",
        "data": {"object": deleted},
    }
    stale_update = {
        "id": "example-event-stale-update",
        "type": "customer.subscription.updated",
        "data": {"object": active},
    }
    assert (await send_webhook(client, created)).status_code == 200
    assert (await send_webhook(client, deleted_event)).status_code == 200
    assert (await send_webhook(client, stale_update)).status_code == 200

    body = await get_subscription(client, test_user_token)
    assert body["status"] == "canceled"
    assert body["cancel_at_period_end"] is True
    assert await entitlements_service.tier_of(db_session, test_user) == 0


async def test_duplicate_event_returns_duplicate_without_reprocessing(
    client,
    test_user,
    db_session,
    stripe_with_subscriptions,
):
    period_end = datetime.now(timezone.utc) + timedelta(days=30)
    subscriptions = {
        "example-subscription": subscription(
            "example-subscription",
            "example-customer",
            "example-price-500",
            period_end,
            user_id=test_user.id,
        )
    }
    fake = stripe_with_subscriptions(subscriptions)
    event = {
        "id": "example-event-duplicate",
        "type": "invoice.paid",
        "data": {
            "object": {
                "subscription": "example-subscription",
                "client_reference_id": str(test_user.id),
            }
        },
    }

    first = await send_webhook(client, event)
    assert first.status_code == 200
    assert await entitlements_service.tier_of(db_session, test_user) == 500

    second = await send_webhook(client, event)
    assert second.status_code == 200
    assert second.json()["duplicate"] is True
    assert fake.calls.count(("GET", "/subscriptions/example-subscription", None)) == 1


async def test_invalid_signature_returns_400_without_recording_event(
    client,
    db_session,
    stripe,
):
    event_id = "example-event-invalid-signature"
    body = json.dumps(
        {"id": event_id, "type": "invoice.paid", "data": {"object": {}}}
    ).encode()
    response = await client.post(
        "/api/billing/webhook",
        content=body,
        headers={"Stripe-Signature": "t=1,v1=example-invalid-signature"},
    )

    assert response.status_code == 400
    recorded = await db_session.execute(
        select(BillingEvent).where(BillingEvent.event_id == event_id)
    )
    assert recorded.scalar_one_or_none() is None
