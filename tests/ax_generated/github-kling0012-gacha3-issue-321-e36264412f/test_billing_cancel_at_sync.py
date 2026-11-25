"""ポータルの cancel_at による解約予約を課金同期が反映することを確かめる。"""

import hashlib
import hmac
import json
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest
from alembic import op
from alembic.config import Config
from alembic.script import ScriptDirectory

from app.config import settings
from app.services import billing
from app.services import entitlements as ent


REPOSITORY_ROOT = Path(__file__).resolve().parents[3]
SECRET = "example-whsec"


class FakeStripe:
    def __init__(self):
        self.calls = []

    async def request(self, method, path, data=None):
        self.calls.append((method, path, data))
        return 200, {}


@pytest.fixture
def stripe(monkeypatch):
    values = {
        "BILLING_ENABLED": True,
        "STRIPE_SECRET_KEY": "example-secret-key",
        "STRIPE_WEBHOOK_SECRET": SECRET,
        "STRIPE_PRICE_300": "price-example-300",
        "STRIPE_PRICE_500": "price-example-500",
    }
    for key, value in values.items():
        monkeypatch.setattr(settings, key, value)
    fake = FakeStripe()
    monkeypatch.setattr(billing, "_request", fake.request)
    return fake


def subscription_object(subscription_id, customer_id, price_id, period_end, *, user_id, cancel_at=None):
    return {
        "id": subscription_id,
        "customer": customer_id,
        "status": "active",
        "cancel_at_period_end": False,
        "cancel_at": cancel_at,
        "current_period_end": int(period_end.timestamp()),
        "metadata": {"user_id": str(user_id)},
        "items": {"data": [{"id": "item-example", "price": {"id": price_id}}]},
    }


def signature(body):
    timestamp = int(time.time())
    digest = hmac.new(SECRET.encode(), f"{timestamp}.".encode() + body, hashlib.sha256).hexdigest()
    return f"t={timestamp},v1={digest}"


async def send_webhook(client, event):
    body = json.dumps(event).encode()
    response = await client.post(
        "/api/billing/webhook",
        content=body,
        headers={"Stripe-Signature": signature(body), "Content-Type": "application/json"},
    )
    assert response.status_code == 200


async def get_subscription(client, token):
    response = await client.get(
        "/api/billing/subscription",
        headers={"Authorization": f"Bearer {token}"},
    )
    assert response.status_code == 200
    return response.json()


async def test_subscription_updated_with_cancel_at_marks_scheduled_cancellation(
    client,
    test_user,
    test_user_token,
    stripe,
):
    period_end = datetime.now(timezone.utc) + timedelta(days=20)
    scheduled = subscription_object(
        "sub-example",
        "cus-example",
        "price-example-500",
        period_end,
        user_id=test_user.id,
        cancel_at=int(period_end.timestamp()),
    )
    await send_webhook(client, {
        "id": "event-example-scheduled",
        "type": "customer.subscription.updated",
        "data": {"object": scheduled},
    })

    body = await get_subscription(client, test_user_token)
    assert body["cancel_at_period_end"] is True


async def test_scheduled_cancel_with_pending_tier_does_not_grant_downgrade_after_period(
    client,
    test_user,
    test_user_token,
    db_session,
    stripe,
):
    period_end = datetime.now(timezone.utc) + timedelta(days=20)
    active = subscription_object(
        "sub-example",
        "cus-example",
        "price-example-500",
        period_end,
        user_id=test_user.id,
    )
    await send_webhook(client, {
        "id": "event-example-active",
        "type": "customer.subscription.created",
        "data": {"object": active},
    })

    scheduled = subscription_object(
        "sub-example",
        "cus-example",
        "price-example-300",
        period_end,
        user_id=test_user.id,
        cancel_at=int(period_end.timestamp()),
    )
    await send_webhook(client, {
        "id": "event-example-downgrade",
        "type": "customer.subscription.updated",
        "data": {"object": scheduled},
    })

    before_period_end = period_end - timedelta(days=1)
    assert await ent.tier_of(db_session, test_user, before_period_end) == 500
    after_period_end = period_end + timedelta(minutes=1)
    assert await ent.tier_of(db_session, test_user, after_period_end) == 0


async def test_subscription_updated_without_cancel_at_reverts_scheduled_cancellation(
    client,
    test_user,
    test_user_token,
    stripe,
):
    period_end = datetime.now(timezone.utc) + timedelta(days=20)
    scheduled = subscription_object(
        "sub-example",
        "cus-example",
        "price-example-500",
        period_end,
        user_id=test_user.id,
        cancel_at=int(period_end.timestamp()),
    )
    await send_webhook(client, {
        "id": "event-example-scheduled",
        "type": "customer.subscription.updated",
        "data": {"object": scheduled},
    })

    resumed = subscription_object(
        "sub-example",
        "cus-example",
        "price-example-500",
        period_end,
        user_id=test_user.id,
    )
    await send_webhook(client, {
        "id": "event-example-resumed",
        "type": "customer.subscription.updated",
        "data": {"object": resumed},
    })

    body = await get_subscription(client, test_user_token)
    assert body["cancel_at_period_end"] is False


def test_migration_adds_nullable_cancel_at_to_subscriptions(monkeypatch):
    alembic_config = Config(str(REPOSITORY_ROOT / "backend" / "alembic.ini"))
    alembic_config.set_main_option(
        "script_location",
        str(REPOSITORY_ROOT / "backend" / "alembic"),
    )
    script_directory = ScriptDirectory.from_config(alembic_config)
    revision = script_directory.revision_map.get_revision("subscription_cancel_at_001")
    if revision is None:
        pytest.fail("revision subscription_cancel_at_001 が見つからない")

    added_columns = []

    def record_add_column(table_name, column, **kwargs):
        added_columns.append((table_name, column))

    monkeypatch.setattr(op, "add_column", record_add_column)
    revision.module.upgrade()

    matching = [
        column
        for table_name, column in added_columns
        if table_name == "subscriptions" and column.name == "cancel_at"
    ]
    assert len(matching) == 1
    assert matching[0].nullable is True
