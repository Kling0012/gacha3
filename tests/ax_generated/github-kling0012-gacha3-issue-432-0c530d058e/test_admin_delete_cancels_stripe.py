"""サイト管理で利用者を消すときに Stripe の契約を止める（issue #432）。

消す前に LIVE の契約を止める。止められなければ削除しない。
消した人の通知は 500 にせず 200 で受け、sync は行を作らない。
Stripe は試験の中の偽物（billing._request を差し替え）だけで、外部には触れない。
"""
import hashlib
import hmac
import json
import time
from datetime import datetime, timedelta, timezone

import pytest
from sqlalchemy import func, select, text

from app.config import settings
from app.models.billing import Subscription
from app.services import billing

SECRET = "example-webhook-secret"
DAY = 86400


class FakeStripe:
    """Stripe の HTTP の偽物。止める呼び出し（DELETE か cancel_at_period_end）を記録する。"""

    def __init__(self):
        self.subs = {}
        self.calls = []
        self.cancel_status = 200
        self.on_cancel = None

    def add_sub(self, sid, cus, price, end, *, status="active", uid=None):
        sub = {
            "id": sid,
            "customer": cus,
            "status": status,
            "cancel_at_period_end": False,
            "current_period_end": end,
            "metadata": {"user_id": str(uid)} if uid is not None else {},
            "items": {"data": [{"id": "item-example", "price": {"id": price}}]},
        }
        self.subs[sid] = sub
        return sub

    async def request(self, method, path, data=None):
        self.calls.append((method, path, data))
        if method == "GET" and path.startswith("/subscriptions/"):
            return 200, self.subs[path.split("/")[2]]
        if method == "DELETE" and path.startswith("/subscriptions/"):
            if self.on_cancel is not None:
                await self.on_cancel(path)
            if self.cancel_status >= 400:
                return self.cancel_status, {"error": {"message": "contract could not be stopped"}}
            sub = self.subs[path.split("/")[2]]
            sub["status"] = "canceled"
            return 200, sub
        if method == "POST" and path.startswith("/subscriptions/"):
            if (data or {}).get("cancel_at_period_end") is True:
                if self.on_cancel is not None:
                    await self.on_cancel(path)
                if self.cancel_status >= 400:
                    return self.cancel_status, {"error": {"message": "contract could not be stopped"}}
                sub = self.subs[path.split("/")[2]]
                sub["cancel_at_period_end"] = True
                return 200, sub
            return 200, self.subs[path.split("/")[2]]
        return 404, {}


@pytest.fixture
def stripe(monkeypatch):
    for key, value in {
        "BILLING_ENABLED": True,
        "STRIPE_SECRET_KEY": "example-secret-key",
        "STRIPE_WEBHOOK_SECRET": SECRET,
        "STRIPE_PRICE_300": "price-example-300",
        "STRIPE_PRICE_500": "price-example-500",
    }.items():
        monkeypatch.setattr(settings, key, value)
    fake = FakeStripe()
    monkeypatch.setattr(billing, "_request", fake.request)
    return fake


def auth(token):
    return {"Authorization": f"Bearer {token}"}


def signature(body):
    timestamp = int(time.time())
    digest = hmac.new(SECRET.encode(), f"{timestamp}.".encode() + body, hashlib.sha256).hexdigest()
    return f"t={timestamp},v1={digest}"


async def send_webhook(client, event):
    body = json.dumps(event).encode()
    return await client.post(
        "/api/billing/webhook",
        content=body,
        headers={"Stripe-Signature": signature(body), "Content-Type": "application/json"},
    )


async def add_sub_row(db, uid, *, sid="sub-example", status="active", cus="cus-example"):
    row = Subscription(
        user_id=uid,
        provider="stripe",
        customer_id=cus,
        subscription_id=sid,
        price="price-example-500",
        tier=500,
        status=status,
        current_period_end=datetime.now(timezone.utc) + timedelta(days=20),
    )
    db.add(row)
    await db.commit()
    return row


async def user_exists(db, uid):
    count = await db.execute(text("SELECT count(*) FROM users WHERE id = :uid"), {"uid": uid})
    return count.scalar_one() == 1


async def sub_row_count(db, uid):
    return (await db.execute(
        select(func.count()).select_from(Subscription).where(Subscription.user_id == uid)
    )).scalar_one()


def stop_calls(fake):
    """契約を止める呼び出し。すぐ止める（DELETE）と期間の終わりで止める（cancel_at_period_end）のどちらでもよい。"""
    return [
        call for call in fake.calls
        if (call[0] == "DELETE" and call[1].startswith("/subscriptions/"))
        or (call[0] == "POST" and call[1].startswith("/subscriptions/")
            and (call[2] or {}).get("cancel_at_period_end") is True)
    ]


async def test_admin_delete_live_subscription_stops_contract_before_removing_user(
    client, super_admin_token, test_user, db_session, stripe
):
    stripe.add_sub("sub-example", "cus-example", "price-example-500", int(time.time()) + 20 * DAY, uid=test_user.id)
    await add_sub_row(db_session, test_user.id)

    seen = {}

    async def on_cancel(path):
        seen["path"] = path
        seen["user_present"] = await user_exists(db_session, test_user.id)

    stripe.on_cancel = on_cancel

    response = await client.delete(f"/api/auth/admin/users/{test_user.id}", headers=auth(super_admin_token))

    assert response.status_code == 200, response.text
    calls = stop_calls(stripe)
    assert len(calls) == 1, stripe.calls
    assert calls[0][1] == "/subscriptions/sub-example"
    assert seen.get("user_present") is True, "契約を止める時点で利用者はまだ居なければならない"


async def test_admin_delete_live_subscription_removes_user_and_subscription_rows(
    client, super_admin_token, test_user, db_session, stripe
):
    await db_session.execute(text("PRAGMA foreign_keys=ON"))
    stripe.add_sub("sub-example", "cus-example", "price-example-500", int(time.time()) + 20 * DAY, uid=test_user.id)
    await add_sub_row(db_session, test_user.id)

    response = await client.delete(f"/api/auth/admin/users/{test_user.id}", headers=auth(super_admin_token))

    assert response.status_code == 200, response.text
    assert await user_exists(db_session, test_user.id) is False
    assert await sub_row_count(db_session, test_user.id) == 0


async def test_admin_delete_refuses_when_contract_cannot_be_stopped(
    client, super_admin_token, test_user, db_session, stripe
):
    stripe.add_sub("sub-example", "cus-example", "price-example-500", int(time.time()) + 20 * DAY, uid=test_user.id)
    stripe.cancel_status = 402
    await add_sub_row(db_session, test_user.id)

    response = await client.delete(f"/api/auth/admin/users/{test_user.id}", headers=auth(super_admin_token))

    assert response.status_code >= 400, response.text
    assert await user_exists(db_session, test_user.id) is True
    assert await sub_row_count(db_session, test_user.id) == 1


async def test_admin_delete_without_billing_configured_does_not_call_stripe(
    client, super_admin_token, test_user, db_session, monkeypatch
):
    calls = []

    async def record(method, path, data=None):
        calls.append((method, path, data))
        return 200, {}

    monkeypatch.setattr(settings, "BILLING_ENABLED", False)
    monkeypatch.setattr(settings, "STRIPE_SECRET_KEY", "")
    monkeypatch.setattr(settings, "STRIPE_PRICE_300", "")
    monkeypatch.setattr(settings, "STRIPE_PRICE_500", "")
    monkeypatch.setattr(billing, "_request", record)
    await add_sub_row(db_session, test_user.id)

    response = await client.delete(f"/api/auth/admin/users/{test_user.id}", headers=auth(super_admin_token))

    assert response.status_code == 200, response.text
    assert calls == []
    assert await user_exists(db_session, test_user.id) is False


async def test_admin_delete_non_live_subscription_does_not_call_stripe(
    client, super_admin_token, test_user, db_session, stripe
):
    stripe.add_sub("sub-example", "cus-example", "price-example-500", int(time.time()) + 20 * DAY,
                   status="canceled", uid=test_user.id)
    await add_sub_row(db_session, test_user.id, status="canceled")

    response = await client.delete(f"/api/auth/admin/users/{test_user.id}", headers=auth(super_admin_token))

    assert response.status_code == 200, response.text
    assert stop_calls(stripe) == []
    assert await user_exists(db_session, test_user.id) is False


async def test_admin_delete_without_subscription_row_does_not_call_stripe(
    client, super_admin_token, test_user, db_session, stripe
):
    response = await client.delete(f"/api/auth/admin/users/{test_user.id}", headers=auth(super_admin_token))

    assert response.status_code == 200, response.text
    assert stripe.calls == []
    assert await user_exists(db_session, test_user.id) is False


async def test_sync_missing_user_returns_none_without_creating_subscription(db_session):
    missing_uid = 987654
    sub = {
        "id": "sub-gone",
        "customer": "cus-gone",
        "status": "active",
        "current_period_end": int(time.time()) + 20 * DAY,
        "metadata": {"user_id": str(missing_uid)},
        "items": {"data": [{"id": "item-example", "price": {"id": "price-example-500"}}]},
    }

    result = await billing.sync(db_session, sub, missing_uid)

    assert result is None
    assert await sub_row_count(db_session, missing_uid) == 0


async def test_checkout_webhook_for_deleted_user_returns_200(
    client, super_admin_token, test_user, db_session, stripe
):
    uid = test_user.id
    deleted = await client.delete(f"/api/auth/admin/users/{uid}", headers=auth(super_admin_token))
    assert deleted.status_code == 200, deleted.text
    stripe.add_sub("sub-gone", "cus-gone", "price-example-500", int(time.time()) + 20 * DAY, uid=uid)

    response = await send_webhook(client, {
        "id": "event-example-checkout-gone",
        "type": "checkout.session.completed",
        "data": {"object": {"subscription": "sub-gone", "client_reference_id": str(uid)}},
    })

    assert response.status_code == 200, response.text
    assert await sub_row_count(db_session, uid) == 0


async def test_subscription_webhook_for_deleted_user_returns_200_and_leaves_no_row(
    client, super_admin_token, test_user, db_session, stripe
):
    await db_session.execute(text("PRAGMA foreign_keys=ON"))
    uid = test_user.id
    deleted = await client.delete(f"/api/auth/admin/users/{uid}", headers=auth(super_admin_token))
    assert deleted.status_code == 200, deleted.text
    sub = stripe.add_sub("sub-gone", "cus-gone", "price-example-500", int(time.time()) + 20 * DAY, uid=uid)

    response = await send_webhook(client, {
        "id": "event-example-subscription-gone",
        "type": "customer.subscription.updated",
        "data": {"object": sub},
    })

    assert response.status_code == 200, response.text
    assert await sub_row_count(db_session, uid) == 0
