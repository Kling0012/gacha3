"""招待チケット使用の競合状態（二重適用）防止と Stripe Idempotency-Key の回帰テスト。"""
import asyncio
from datetime import datetime, timedelta, timezone

import httpx
import pytest
from httpx import ASGITransport, AsyncClient
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from app.config import settings
from app.database import Base, get_db
from app.main import app
from app.models.billing import Entitlement, InviteTicket, Subscription
from app.models.user import User
from app.services import billing
from app.utils.security import create_access_token, hash_password


@pytest.fixture
async def concurrent_env(tmp_path, monkeypatch):
    """リクエストごとに独立した AsyncSession を返すファイルベース SQLite 環境。"""
    db_file = tmp_path / "ticket_race.db"
    engine = create_async_engine(
        f"sqlite+aiosqlite:///{db_file}",
        connect_args={"check_same_thread": False},
        echo=False,
    )
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)

    session_factory = async_sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)

    async def override_get_db():
        async with session_factory() as session:
            yield session

    app.dependency_overrides[get_db] = override_get_db
    for k, v in {
        "BILLING_ENABLED": True,
        "STRIPE_SECRET_KEY": "sk_test_race",
        "STRIPE_PRICE_300": "price_300",
        "STRIPE_PRICE_500": "price_500",
        "STRIPE_API_BASE": "https://stripe.test/v1",
    }.items():
        monkeypatch.setattr(settings, k, v)

    try:
        yield session_factory
    finally:
        app.dependency_overrides.clear()
        await engine.dispose()


async def _seed_subscriber_with_ticket(session_factory, *, with_sub: bool = True):
    now = datetime.now(timezone.utc)
    period_end = now + timedelta(days=10)
    async with session_factory() as db:
        user = User(
            email="race500@example.com",
            password_hash=hash_password("password123"),
            is_active=True,
            email_verified_at=now,
        )
        db.add(user)
        await db.flush()
        if with_sub:
            db.add(
                Subscription(
                    user_id=user.id,
                    provider="stripe",
                    customer_id="cus_test_500",
                    subscription_id="sub_test_500",
                    price="price_500",
                    tier=500,
                    status="active",
                    current_period_end=period_end,
                )
            )
            db.add(
                Entitlement(
                    user_id=user.id,
                    tier=500,
                    source="subscription",
                    starts_at=now - timedelta(days=1),
                    ends_at=period_end + timedelta(days=2),
                    ref_id="sub_test_500",
                )
            )
        ticket = InviteTicket(user_id=user.id)
        db.add(ticket)
        await db.commit()
        await db.refresh(user)
        await db.refresh(ticket)
        return user, ticket.id, int(period_end.timestamp())


async def test_concurrent_use_ticket_on_500_sub_redeems_once(concurrent_env, monkeypatch):
    """500 サブスク中に 1 枚のチケットへ同時 POST しても、1 回だけ 200・Stripe 呼び出しも 1 回のみ。"""
    session_factory = concurrent_env
    user, ticket_id, period_end_ts = await _seed_subscriber_with_ticket(session_factory, with_sub=True)
    headers = {"Authorization": f"Bearer {create_access_token({'sub': user.id})}"}

    stripe_calls: list[dict] = []

    async def handler(request: httpx.Request) -> httpx.Response:
        stripe_calls.append(
            {
                "method": request.method,
                "path": request.url.path,
                "idempotency_key": request.headers.get("idempotency-key"),
                "body": request.content.decode(),
            }
        )
        # 外部 HTTP 呼び出し中の並列実行を再現する
        await asyncio.sleep(0.05)
        new_end = period_end_ts + settings.INVITE_TICKET_DAYS * 86400
        return httpx.Response(
            200,
            json={
                "id": "sub_test_500",
                "customer": "cus_test_500",
                "status": "trialing",
                "cancel_at_period_end": False,
                "current_period_end": new_end,
                "metadata": {"user_id": str(user.id)},
                "items": {"data": [{"id": "si_1", "price": {"id": "price_500"}}]},
            },
        )

    monkeypatch.setattr(billing, "_transport", httpx.MockTransport(handler))

    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test", timeout=15) as client:
        r1, r2 = await asyncio.gather(
            client.post("/api/me/tickets/use", json={"id": ticket_id}, headers=headers),
            client.post("/api/me/tickets/use", json={"id": ticket_id}, headers=headers),
        )

    statuses = sorted([r1.status_code, r2.status_code])
    assert statuses == [200, 400], (r1.status_code, r1.text, r2.status_code, r2.text)
    assert len(stripe_calls) == 1
    assert stripe_calls[0]["path"] == "/v1/subscriptions/sub_test_500"
    assert stripe_calls[0]["idempotency_key"] == f"invite-ticket-extend:{ticket_id}"

    async with session_factory() as db:
        ticket = await db.get(InviteTicket, ticket_id)
        assert ticket is not None and ticket.used_at is not None


async def test_concurrent_use_ticket_without_id_on_500_sub_redeems_once(concurrent_env, monkeypatch):
    """チケット ID 未指定で同時 POST しても、1 枚しかないチケットは 1 回だけ消費される。"""
    session_factory = concurrent_env
    user, ticket_id, period_end_ts = await _seed_subscriber_with_ticket(session_factory, with_sub=True)
    headers = {"Authorization": f"Bearer {create_access_token({'sub': user.id})}"}

    stripe_calls: list[dict] = []

    async def handler(request: httpx.Request) -> httpx.Response:
        stripe_calls.append({"path": request.url.path, "idempotency_key": request.headers.get("idempotency-key")})
        await asyncio.sleep(0.05)
        new_end = period_end_ts + settings.INVITE_TICKET_DAYS * 86400
        return httpx.Response(
            200,
            json={
                "id": "sub_test_500",
                "customer": "cus_test_500",
                "status": "trialing",
                "cancel_at_period_end": False,
                "current_period_end": new_end,
                "metadata": {"user_id": str(user.id)},
                "items": {"data": [{"id": "si_1", "price": {"id": "price_500"}}]},
            },
        )

    monkeypatch.setattr(billing, "_transport", httpx.MockTransport(handler))

    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test", timeout=15) as client:
        r1, r2 = await asyncio.gather(
            client.post("/api/me/tickets/use", json={}, headers=headers),
            client.post("/api/me/tickets/use", json={}, headers=headers),
        )

    assert sorted([r1.status_code, r2.status_code]) == [200, 400]
    assert len(stripe_calls) == 1
    assert stripe_calls[0]["idempotency_key"] == f"invite-ticket-extend:{ticket_id}"


async def test_stripe_error_restores_used_at_to_null_and_allows_retry(concurrent_env, monkeypatch):
    """Stripe がエラーを返した場合は used_at を NULL に戻し、再試行で成功する。"""
    session_factory = concurrent_env
    user, ticket_id, period_end_ts = await _seed_subscriber_with_ticket(session_factory, with_sub=True)
    headers = {"Authorization": f"Bearer {create_access_token({'sub': user.id})}"}

    should_fail = {"value": True}
    seen_keys: list[str | None] = []

    async def handler(request: httpx.Request) -> httpx.Response:
        seen_keys.append(request.headers.get("idempotency-key"))
        if should_fail["value"]:
            return httpx.Response(500, json={"error": {"message": "stripe unavailable"}})
        new_end = period_end_ts + settings.INVITE_TICKET_DAYS * 86400
        return httpx.Response(
            200,
            json={
                "id": "sub_test_500",
                "customer": "cus_test_500",
                "status": "trialing",
                "cancel_at_period_end": False,
                "current_period_end": new_end,
                "metadata": {"user_id": str(user.id)},
                "items": {"data": [{"id": "si_1", "price": {"id": "price_500"}}]},
            },
        )

    monkeypatch.setattr(billing, "_transport", httpx.MockTransport(handler))

    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test", timeout=15) as client:
        r_fail = await client.post("/api/me/tickets/use", json={"id": ticket_id}, headers=headers)
        assert r_fail.status_code == 502

        async with session_factory() as db:
            ticket = await db.get(InviteTicket, ticket_id)
            assert ticket is not None and ticket.used_at is None

        should_fail["value"] = False
        r_ok = await client.post("/api/me/tickets/use", json={"id": ticket_id}, headers=headers)
        assert r_ok.status_code == 200
        assert r_ok.json()["mode"] == "extend_subscription"

    assert seen_keys == [f"invite-ticket-extend:{ticket_id}", f"invite-ticket-extend:{ticket_id}"]
    async with session_factory() as db:
        ticket = await db.get(InviteTicket, ticket_id)
        assert ticket is not None and ticket.used_at is not None


async def test_concurrent_use_ticket_entitlement_mode_redeems_once(concurrent_env):
    """サブスクなし（entitlement 付与）でも同時 POST で二重付与されない。"""
    session_factory = concurrent_env
    user, ticket_id, _ = await _seed_subscriber_with_ticket(session_factory, with_sub=False)
    headers = {"Authorization": f"Bearer {create_access_token({'sub': user.id})}"}

    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test", timeout=15) as client:
        r1, r2 = await asyncio.gather(
            client.post("/api/me/tickets/use", json={"id": ticket_id}, headers=headers),
            client.post("/api/me/tickets/use", json={"id": ticket_id}, headers=headers),
        )

    assert sorted([r1.status_code, r2.status_code]) == [200, 400]
    async with session_factory() as db:
        rows = (
            await db.execute(
                select(Entitlement).where(Entitlement.user_id == user.id, Entitlement.source == "ticket")
            )
        ).scalars().all()
        assert len(rows) == 1
        assert rows[0].ref_id == f"ticket:{ticket_id}"


async def test_request_uses_context_idempotency_key_when_set(monkeypatch):
    """billing._request は _request_idempotency_key が設定されていればそれを使い、未設定なら UUID を使う。"""
    seen_keys: list[str | None] = []

    def handler(req: httpx.Request) -> httpx.Response:
        seen_keys.append(req.headers.get("idempotency-key"))
        return httpx.Response(200, json={"ok": True})

    monkeypatch.setattr(settings, "STRIPE_SECRET_KEY", "sk_test_x")
    monkeypatch.setattr(settings, "STRIPE_API_BASE", "https://stripe.test/v1")
    monkeypatch.setattr(billing, "_transport", httpx.MockTransport(handler))

    token = billing._request_idempotency_key.set("invite-ticket-extend:42")
    try:
        st, _ = await billing._request("POST", "/subscriptions/sub_1", {"proration_behavior": "none"})
        assert st == 200
    finally:
        billing._request_idempotency_key.reset(token)

    st, _ = await billing._request("POST", "/subscriptions/sub_1", {"proration_behavior": "none"})
    assert st == 200

    assert seen_keys[0] == "invite-ticket-extend:42"
    assert seen_keys[1] is not None and seen_keys[1] != "invite-ticket-extend:42" and len(seen_keys[1]) == 32
