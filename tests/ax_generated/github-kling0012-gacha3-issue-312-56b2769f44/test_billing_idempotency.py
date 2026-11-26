"""Customer 作成・Checkout・重複サブスク webhook の冪等の振る舞いを確かめる。"""

import hashlib
import hmac
import json
import re
from pathlib import Path
import time

import httpx
import pytest
from alembic.config import Config
from alembic.script import ScriptDirectory
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.config import settings
from app.database import Base
from app.models.billing import Entitlement
from app.services import billing


STRIPE_API_VERSION = "2026-11-01"
WEBHOOK_SECRET = "example-webhook-secret"
MIGRATION_ID = "billing_idempotency_001"


def configure_billing(monkeypatch: pytest.MonkeyPatch) -> None:
    values = {
        "BILLING_ENABLED": True,
        "STRIPE_SECRET_KEY": "example-stripe-secret-key",
        "STRIPE_WEBHOOK_SECRET": WEBHOOK_SECRET,
        "STRIPE_PRICE_300": "example-price-300",
        "STRIPE_PRICE_500": "example-price-500",
    }
    for key, value in values.items():
        monkeypatch.setattr(settings, key, value)
    if hasattr(settings, "STRIPE_API_VERSION"):
        monkeypatch.setattr(settings, "STRIPE_API_VERSION", STRIPE_API_VERSION)


def sign(payload: bytes, timestamp: int | None = None) -> str:
    timestamp = timestamp or int(time.time())
    signed = f"{timestamp}.".encode() + payload
    signature = hmac.new(WEBHOOK_SECRET.encode(), signed, hashlib.sha256).hexdigest()
    return f"t={timestamp},v1={signature}"


async def send_webhook(client, event: dict) -> httpx.Response:
    payload = json.dumps(event).encode()
    return await client.post(
        "/api/billing/webhook",
        content=payload,
        headers={"Stripe-Signature": sign(payload), "Content-Type": "application/json"},
    )


def subscription(subscription_id, customer_id, price_id, period_end, user_id):
    return {
        "id": subscription_id,
        "customer": customer_id,
        "status": "active",
        "cancel_at_period_end": False,
        "current_period_end": period_end,
        "metadata": {"user_id": str(user_id)},
        "items": {"data": [{"id": f"si-{subscription_id}", "price": {"id": price_id}}]},
    }


async def test_concurrent_customer_requests_call_stripe_once(test_engine, test_user, monkeypatch):
    configure_billing(monkeypatch)
    customer_calls = []

    async def fake_request(method, path, data=None):
        if method == "POST" and path == "/customers":
            customer_calls.append(data)
        return 200, {"id": "example-customer"}

    monkeypatch.setattr(billing, "_request", fake_request)
    session_factory = async_sessionmaker(test_engine, class_=AsyncSession, expire_on_commit=False)

    async def create():
        async with session_factory() as session:
            return await billing.ensure_customer(session, test_user)

    import asyncio

    results = await asyncio.gather(create(), create(), return_exceptions=True)

    assert len(customer_calls) == 1
    assert all(not isinstance(result, BaseException) for result in results)


async def test_failed_customer_creation_retry_uses_new_idempotency_key(test_engine, test_user, monkeypatch):
    configure_billing(monkeypatch)
    idempotency_keys = []

    def handler(request: httpx.Request):
        idempotency_keys.append(request.headers.get("Idempotency-Key"))
        if len(idempotency_keys) == 1:
            return httpx.Response(500, json={"error": {"message": "temporary failure"}})
        return httpx.Response(200, json={"id": "example-customer"})

    monkeypatch.setattr(billing, "_transport", httpx.MockTransport(handler))
    session_factory = async_sessionmaker(test_engine, class_=AsyncSession, expire_on_commit=False)

    async with session_factory() as first_session:
        try:
            await billing.ensure_customer(first_session, test_user)
        except billing.StripeError:
            await first_session.rollback()
        else:
            raise AssertionError("最初の Stripe 失敗を伝播させること")

    async with session_factory() as second_session:
        row = await billing.ensure_customer(second_session, test_user)

    assert row.customer_id == "example-customer"
    assert len(idempotency_keys) == 2
    assert idempotency_keys[0]
    assert idempotency_keys[1]
    assert idempotency_keys[0] != idempotency_keys[1]


async def test_checkout_request_started_before_first_commit_reuses_same_session(test_engine, test_user, monkeypatch):
    configure_billing(monkeypatch)
    checkout_calls = []

    async def fake_request(method, path, data=None):
        if method == "POST" and path == "/checkout/sessions":
            checkout_calls.append(data)
            return 200, {"url": f"https://stripe.example.com/checkout/{len(checkout_calls)}"}
        if method == "POST" and path == "/customers":
            return 200, {"id": "example-customer"}
        raise AssertionError(f"予期しない Stripe 要求: {method} {path}")

    monkeypatch.setattr(billing, "_request", fake_request)
    session_factory = async_sessionmaker(test_engine, class_=AsyncSession, expire_on_commit=False)

    async def checkout():
        async with session_factory() as session:
            return await billing.checkout_url(session, test_user, 500)

    first_url = await checkout()
    second_url = await checkout()

    assert len(checkout_calls) == 1
    assert first_url == second_url


async def test_stripe_post_requests_send_idempotency_and_pinned_version(monkeypatch):
    configure_billing(monkeypatch)
    seen_headers = []

    def handler(request: httpx.Request):
        seen_headers.append(
            (
                request.url.path,
                request.headers.get("Idempotency-Key"),
                request.headers.get("Stripe-Version"),
            )
        )
        if request.url.path.endswith("/customers"):
            return httpx.Response(200, json={"id": "example-customer"})
        if request.url.path.endswith("/checkout/sessions"):
            return httpx.Response(200, json={"url": "https://stripe.example.com/checkout"})
        if request.url.path.endswith("/subscriptions/example-subscription"):
            return httpx.Response(200, json={"id": "example-subscription"})
        if request.url.path.endswith("/billing_portal/sessions"):
            return httpx.Response(200, json={"url": "https://stripe.example.com/portal"})
        return httpx.Response(404, json={})

    monkeypatch.setattr(billing, "_transport", httpx.MockTransport(handler))
    await billing._request("POST", "/customers", {"email": "user@example.com"})
    await billing._request("POST", "/checkout/sessions", {"mode": "subscription"})
    await billing._request("POST", "/subscriptions/example-subscription", {"trial_end": 1767225600})
    await billing._request("POST", "/billing_portal/sessions", {"customer": "example-customer"})

    assert len(seen_headers) == 4
    for path, idempotency_key, api_version in seen_headers:
        assert idempotency_key, path
        assert api_version == STRIPE_API_VERSION, path


async def setup_two_active_subscriptions(client, test_user):
    period_end = int(time.time()) + 30 * 86400
    subscriptions = {
        "example-subscription-1": subscription(
            "example-subscription-1", "example-customer", "example-price-500", period_end, test_user.id
        ),
        "example-subscription-2": subscription(
            "example-subscription-2", "example-customer", "example-price-500", period_end, test_user.id
        ),
    }

    async def fake_request(method, path, data=None):
        if method == "GET" and path.startswith("/subscriptions/"):
            return 200, subscriptions[path.rsplit("/", 1)[1]]
        return 404, {}

    return subscriptions, fake_request


async def test_second_active_subscription_webhook_records_without_duplicate_entitlement(
    client, test_user, db_session, monkeypatch
):
    configure_billing(monkeypatch)
    subscriptions, fake_request = await setup_two_active_subscriptions(client, test_user)
    stripe_requests = []

    async def request_with_recording(method, path, data=None):
        stripe_requests.append((method, path, data))
        return await fake_request(method, path, data)

    monkeypatch.setattr(billing, "_request", request_with_recording)
    first = await send_webhook(
        client,
        {
            "id": "example-event-1",
            "type": "customer.subscription.created",
            "data": {"object": subscriptions["example-subscription-1"]},
        },
    )
    second = await send_webhook(
        client,
        {
            "id": "example-event-2",
            "type": "customer.subscription.created",
            "data": {"object": subscriptions["example-subscription-2"]},
        },
    )

    assert first.status_code == 200
    assert second.status_code == 200
    assert second.json().get("duplicate_subscription") is True
    entitlements = (
        await db_session.execute(
            select(Entitlement).where(
                Entitlement.user_id == test_user.id, Entitlement.source == "subscription"
            )
        )
    ).scalars().all()
    assert len(entitlements) == 1
    assert not any(
        method == "POST" and path.startswith("/subscriptions/")
        for method, path, _data in stripe_requests
    )


async def test_duplicate_subscription_record_stores_minimum_fields(
    client, test_user, db_session, monkeypatch
):
    configure_billing(monkeypatch)
    subscriptions, fake_request = await setup_two_active_subscriptions(client, test_user)
    monkeypatch.setattr(billing, "_request", fake_request)
    for event_id, subscription_id in [
        ("example-event-1", "example-subscription-1"),
        ("example-event-2", "example-subscription-2"),
    ]:
        await send_webhook(
            client,
            {
                "id": event_id,
                "type": "customer.subscription.created",
                "data": {"object": subscriptions[subscription_id]},
            },
        )

    table = Base.metadata.tables.get("duplicate_subscriptions")
    assert table is not None
    forbidden_columns = {"payload", "raw_payload", "data", "object", "subscription"}
    assert not forbidden_columns.intersection(table.columns.keys())
    count = (await db_session.execute(select(func.count()).select_from(table))).scalar_one()
    assert count == 1


def test_billing_idempotency_migration_adds_duplicate_table_by_revision_id():
    config = Config()
    config.set_main_option("script_location", str(Path("backend/alembic").resolve()))
    script = ScriptDirectory.from_config(config)
    try:
        revision = script.get_revision(MIGRATION_ID)
    except Exception:
        revision = None

    assert revision is not None
    source = open(revision.path, encoding="utf-8").read()
    assert re.search(r'create_table\(\s*"duplicate_subscriptions"', source)
    assert re.search(r'drop_table\(\s*"duplicate_subscriptions"', source)
