"""Checkout Session 作成時に、保存済みの意図の冪等キーを Stripe へ渡すこと（issue #433）。

Stripe へは httpx.MockTransport で応答し、外のネットワークには触れない。
"""
from urllib.parse import urlparse

import httpx
import pytest
from sqlalchemy import select

from app.config import settings
from app.models.billing import CheckoutIntent
from app.services import billing

CUSTOMER_ID = "example-cus-1"
CHECKOUT_URL = "https://checkout.example.com/session"


def _install_transport(monkeypatch, handler):
    monkeypatch.setattr(billing, "_transport", httpx.MockTransport(handler))


@pytest.fixture
def stripe_env(monkeypatch):
    """課金を有効にし、送った要求を記録する偽の Stripe を入れる。"""
    for key, value in {
        "BILLING_ENABLED": True,
        "STRIPE_SECRET_KEY": "example-stripe-secret",
        "STRIPE_PRICE_300": "example-price-300",
        "STRIPE_PRICE_500": "example-price-500",
        "STRIPE_API_BASE": "https://api.stripe.example/v1",
    }.items():
        monkeypatch.setattr(settings, key, value)

    requests = []

    def handler(req: httpx.Request) -> httpx.Response:
        path = urlparse(str(req.url)).path
        requests.append({"method": req.method, "path": path, "headers": dict(req.headers)})
        if path.endswith("/customers"):
            return httpx.Response(200, json={"id": CUSTOMER_ID})
        if path.endswith("/checkout/sessions"):
            return httpx.Response(200, json={"id": "example-cs-1", "url": CHECKOUT_URL})
        return httpx.Response(200, json={})

    _install_transport(monkeypatch, handler)
    return requests


async def _intent(db_session, user_id: int, tier: int) -> CheckoutIntent:
    return (
        await db_session.execute(
            select(CheckoutIntent).where(
                CheckoutIntent.user_id == user_id, CheckoutIntent.tier == tier
            )
        )
    ).scalars().one()


def _checkout_posts(requests):
    return [r for r in requests if r["method"] == "POST" and r["path"].endswith("/checkout/sessions")]


async def test_checkout_url_posts_stored_intent_idempotency_key(
    db_session, test_user, stripe_env
):
    # 受け入れの例: /checkout/sessions に intent.idempotency_key が付く
    url = await billing.checkout_url(db_session, test_user, 300)
    intent = await _intent(db_session, test_user.id, 300)
    posts = _checkout_posts(stripe_env)

    assert url == CHECKOUT_URL
    assert len(posts) == 1
    assert posts[0]["headers"].get("idempotency-key") == intent.idempotency_key


async def test_checkout_url_reuses_intent_key_when_url_missing_on_retry(
    db_session, test_user, stripe_env
):
    # 同じ意図で URL がまだ保存されていない再試行は、同じ鍵を送る
    await billing.checkout_url(db_session, test_user, 300)
    intent = await _intent(db_session, test_user.id, 300)
    key = intent.idempotency_key
    intent.url = None
    await db_session.commit()
    stripe_env.clear()

    await billing.checkout_url(db_session, test_user, 300)
    posts = _checkout_posts(stripe_env)

    assert len(posts) == 1
    assert posts[0]["headers"].get("idempotency-key") == key


async def test_request_does_not_send_idempotency_key_on_get(monkeypatch, stripe_env):
    # してはいけないこと: GET に POST 用の冪等キーを付けない
    token = billing._request_idempotency_key.set("example-intent-key")
    try:
        await billing._request("GET", "/customers")
    finally:
        billing._request_idempotency_key.reset(token)

    gets = [r for r in stripe_env if r["method"] == "GET"]
    assert len(gets) == 1
    assert "idempotency-key" not in gets[0]["headers"]


async def test_request_post_without_intent_key_still_generates_idempotency_key(
    monkeypatch, stripe_env
):
    # 既存の振る舞い: 意図の鍵が無い POST でも鍵は必ず付く
    assert billing._request_idempotency_key.get() is None

    await billing._request("POST", "/customers", {"email": "user@example.com"})

    posts = [r for r in stripe_env if r["method"] == "POST"]
    assert len(posts) == 1
    assert posts[0]["headers"].get("idempotency-key")


async def test_checkout_url_does_not_leak_intent_key_after_success(
    db_session, test_user, stripe_env
):
    # してはいけないこと: Checkout の後に別の POST へ意図の鍵を漏らさない
    await billing.checkout_url(db_session, test_user, 300)
    intent = await _intent(db_session, test_user.id, 300)
    stripe_env.clear()

    await billing._request("POST", "/probe", {})

    posts = [r for r in stripe_env if r["method"] == "POST"]
    assert len(posts) == 1
    assert posts[0]["headers"].get("idempotency-key") != intent.idempotency_key
    assert billing._request_idempotency_key.get() is None


async def test_checkout_url_does_not_leak_intent_key_after_stripe_error(
    db_session, test_user, monkeypatch, stripe_env
):
    # してはいけないこと: Stripe の失敗後も意図の鍵を残さない
    def failing_handler(req: httpx.Request) -> httpx.Response:
        path = urlparse(str(req.url)).path
        if path.endswith("/checkout/sessions"):
            return httpx.Response(402, json={"error": {"message": "example card declined"}})
        return httpx.Response(200, json={"id": CUSTOMER_ID})

    _install_transport(monkeypatch, failing_handler)

    with pytest.raises(billing.StripeError):
        await billing.checkout_url(db_session, test_user, 300)

    assert billing._request_idempotency_key.get() is None


async def test_checkout_url_returns_saved_url_without_new_session(
    db_session, test_user, stripe_env
):
    # してはいけないこと: URL が保存済みの二度押しで新しい Session を作らない
    first = await billing.checkout_url(db_session, test_user, 300)
    stripe_env.clear()

    second = await billing.checkout_url(db_session, test_user, 300)

    assert second == first == CHECKOUT_URL
    assert _checkout_posts(stripe_env) == []


async def test_checkout_url_does_not_send_intent_key_to_customer_creation(
    db_session, test_user, stripe_env
):
    # してはいけないこと: 顧客作成の POST に Checkout の意図の鍵を使わない
    await billing.checkout_url(db_session, test_user, 300)
    intent = await _intent(db_session, test_user.id, 300)

    customer_posts = [r for r in stripe_env if r["method"] == "POST" and r["path"].endswith("/customers")]

    assert len(customer_posts) == 1
    assert customer_posts[0]["headers"].get("idempotency-key") != intent.idempotency_key
