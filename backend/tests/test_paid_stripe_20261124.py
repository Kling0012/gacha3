"""Stripe のサブスク（2026-11-24 段 10）。Stripe は試験の中の偽物（_request を差し替え）。"""
import hashlib
import hmac
import json
import time
from datetime import datetime, timedelta, timezone

import pytest

from app.config import settings
from app.models.billing import InviteTicket
from app.services import billing
from app.services import entitlements as ent

SECRET = "whsec_test"
DAY = 86400


class FakeStripe:
    def __init__(self):
        self.subs, self.calls, self.now = {}, [], int(time.time())

    def sub(self, sid, cus, price, end, status="active", cancel=False, uid=None):
        s = {"id": sid, "customer": cus, "status": status, "cancel_at_period_end": cancel, "current_period_end": end,
             "metadata": {"user_id": str(uid)} if uid else {}, "items": {"data": [{"id": "si_1", "price": {"id": price}}]}}
        self.subs[sid] = s
        return s

    async def req(self, method, path, data=None):
        self.calls.append((method, path, data))
        if path == "/customers":
            return 200, {"id": "cus_1"}
        if path == "/checkout/sessions":
            return 200, {"url": "https://checkout.stripe.test/s1"}
        if path == "/billing_portal/sessions":
            return 200, {"url": "https://billing.stripe.test/p1"}
        if path.startswith("/subscriptions/"):
            s = self.subs[path.split("/")[2]]
            if method == "POST":
                if "items" in (data or {}):
                    s["items"]["data"][0]["price"]["id"] = data["items"][0]["price"]
                if "trial_end" in (data or {}):
                    s["current_period_end"], s["status"] = data["trial_end"], "trialing"
            return 200, s
        return 404, {}


@pytest.fixture
def stripe(monkeypatch):
    for k, v in {"BILLING_ENABLED": True, "STRIPE_SECRET_KEY": "sk_test_x", "STRIPE_WEBHOOK_SECRET": SECRET,
                 "STRIPE_PRICE_300": "price_300", "STRIPE_PRICE_500": "price_500"}.items():
        monkeypatch.setattr(settings, k, v)
    f = FakeStripe()
    monkeypatch.setattr(billing, "_request", f.req)
    return f


def sign(body: bytes, t=None, secret=SECRET):
    t = t or int(time.time())
    return f"t={t},v1=" + hmac.new(secret.encode(), f"{t}.".encode() + body, hashlib.sha256).hexdigest()


async def hook(client, ev, **kw):
    body = json.dumps(ev).encode()
    return await client.post("/api/billing/webhook", content=body, headers={"Stripe-Signature": sign(body, **kw), "Content-Type": "application/json"})


def H(t):
    return {"Authorization": f"Bearer {t}"}


def test_signature():
    b = b'{"a":1}'
    assert billing.verify_signature(b, sign(b), SECRET)
    assert not billing.verify_signature(b, sign(b, secret="other"), SECRET)
    assert not billing.verify_signature(b, sign(b, t=int(time.time()) - 400), SECRET)
    assert not billing.verify_signature(b, "garbage", SECRET)


async def test_off_404(client, test_user_token):
    assert (await client.post("/api/billing/checkout", headers=H(test_user_token), json={"tier": 300})).status_code == 404
    assert (await client.post("/api/billing/webhook", content=b"{}")).status_code == 404


async def test_checkout_then_webhook_gives_500_and_dedupes(client, test_user, test_user_token, db_session, stripe):
    r = await client.post("/api/billing/checkout", headers=H(test_user_token), json={"tier": 500})
    assert r.json()["url"].startswith("https://checkout.stripe.test")
    co = [c for c in stripe.calls if c[1] == "/checkout/sessions"][0][2]
    assert co["mode"] == "subscription" and co["line_items"][0]["price"] == "price_500"
    stripe.sub("sub_1", "cus_1", "price_500", stripe.now + 30 * DAY, uid=test_user.id)
    ev = {"id": "evt_1", "type": "checkout.session.completed", "data": {"object": {"subscription": "sub_1", "client_reference_id": str(test_user.id)}}}
    assert (await hook(client, ev)).status_code == 200
    assert await ent.tier_of(db_session, test_user) == 500
    assert (await hook(client, ev)).json()["duplicate"] is True
    bad = await client.post("/api/billing/webhook", content=b"{}", headers={"Stripe-Signature": "t=1,v1=x"})
    assert bad.status_code == 400


async def test_upgrade_now_downgrade_at_period_end_cancel(client, test_user, test_user_token, db_session, stripe):
    end = stripe.now + 20 * DAY
    s = stripe.sub("sub_1", "cus_1", "price_300", end, uid=test_user.id)
    await hook(client, {"id": "e1", "type": "customer.subscription.created", "data": {"object": s}})
    assert await ent.tier_of(db_session, test_user) == 300
    up = (await client.post("/api/billing/checkout", headers=H(test_user_token), json={"tier": 500})).json()
    assert up["changed"] and up["subscription"]["tier"] == 500
    post = [c for c in stripe.calls if c[0] == "POST" and c[1] == "/subscriptions/sub_1"][-1][2]
    assert post["proration_behavior"] == "always_invoice" and post["payment_behavior"] == "error_if_incomplete"
    assert await ent.tier_of(db_session, test_user) == 500
    down = (await client.post("/api/billing/checkout", headers=H(test_user_token), json={"tier": 300})).json()
    assert down["subscription"]["tier"] == 500 and down["subscription"]["pending_tier"] == 300
    last = [c for c in stripe.calls if c[1] == "/subscriptions/sub_1" and c[0] == "POST"][-1][2]
    assert last["proration_behavior"] == "none" and "payment_behavior" not in last
    assert await ent.tier_of(db_session, test_user) == 500  # 期間の終わりまでは 500
    after = datetime.fromtimestamp(end, tz=timezone.utc) + timedelta(hours=1)
    assert await ent.tier_of(db_session, test_user, after) == 300
    s["status"] = "canceled"
    await hook(client, {"id": "e3", "type": "customer.subscription.deleted", "data": {"object": s}})
    assert await ent.tier_of(db_session, test_user) == 0


async def test_upgrade_payment_failure_keeps_tier(client, test_user, test_user_token, db_session, stripe, monkeypatch):
    s = stripe.sub("sub_1", "cus_1", "price_300", stripe.now + 20 * DAY, uid=test_user.id)
    await hook(client, {"id": "e1", "type": "customer.subscription.created", "data": {"object": s}})
    ok = stripe.req

    async def fail(method, path, data=None):
        if method == "POST" and path == "/subscriptions/sub_1":
            stripe.calls.append((method, path, data))
            return 402, {"error": {"message": "Your card was declined."}}
        return await ok(method, path, data)

    monkeypatch.setattr(billing, "_request", fail)
    r = await client.post("/api/billing/checkout", headers=H(test_user_token), json={"tier": 500})
    assert r.status_code == 502 and "declined" in r.json()["detail"]
    assert await ent.tier_of(db_session, test_user) == 300


async def test_ticket_extends_500_subscription(client, test_user, test_user_token, db_session, stripe):
    end = stripe.now + 10 * DAY
    s = stripe.sub("sub_1", "cus_1", "price_500", end, uid=test_user.id)
    await hook(client, {"id": "e1", "type": "customer.subscription.created", "data": {"object": s}})
    db_session.add(InviteTicket(user_id=test_user.id))
    await db_session.commit()
    r = (await client.post("/api/me/tickets/use", headers=H(test_user_token), json={})).json()
    assert r["mode"] == "extend_subscription"
    trial = [c for c in stripe.calls if c[0] == "POST" and "trial_end" in (c[2] or {})][-1][2]
    assert trial["trial_end"] == end + 14 * DAY and trial["proration_behavior"] == "none"


async def test_flat_form():
    assert billing._flat({"line_items": [{"price": "p", "quantity": 1}], "metadata": {"user_id": 3}, "x": True}) == [
        ("line_items[0][price]", "p"), ("line_items[0][quantity]", "1"), ("metadata[user_id]", "3"), ("x", "true")]


async def test_request_sends_form_with_basic_auth(monkeypatch):
    import httpx
    seen = {}

    def handler(req: httpx.Request):
        seen.update(method=req.method, url=str(req.url), body=req.content.decode(), auth=req.headers.get("authorization"),
                    ctype=req.headers.get("content-type"))
        return httpx.Response(200, json={"id": "cus_9"})
    monkeypatch.setattr(settings, "STRIPE_SECRET_KEY", "sk_test_x")
    monkeypatch.setattr(settings, "STRIPE_API_BASE", "https://stripe.test/v1")
    monkeypatch.setattr(billing, "_transport", httpx.MockTransport(handler))
    st, body = await billing._request("POST", "/customers", {"email": "a@b.c", "metadata": {"user_id": 3}})
    assert st == 200 and body["id"] == "cus_9"
    assert seen["url"] == "https://stripe.test/v1/customers" and seen["ctype"] == "application/x-www-form-urlencoded"
    assert seen["body"] == "email=a%40b.c&metadata%5Buser_id%5D=3" and seen["auth"].startswith("Basic ")
    st, _ = await billing._request("GET", "/subscriptions/sub_1")
    assert seen["method"] == "GET" and seen["body"] == ""


def test_stripe_api_version_default_is_a_real_name():
    # Stripe の版は「日付.名前」。日付だけだと Invalid Stripe API version で全部 400（#330）
    import re
    from app.config import Settings
    assert re.fullmatch(r"\d{4}-\d{2}-\d{2}\.[a-z]+", Settings.model_fields["STRIPE_API_VERSION"].default)
