"""500→300 の下げを待っている間に招待チケットを使っても、その場で 300 に下がらない。

受け入れ例: 500 で契約し、300 への変更を出し、チケットを使う。直後も tier_of == 500 で、
元の期間の終わりまで 500 の権利が残る。

境界の例:
- チケットを使った直後に 300 の権利が始まらない（下げの予約は期間の終わりまで待つ）。
- 払った 500 の期間の権利を失わない（subscription の 500 が元の期間の終わりまで残る）。
- 下げの予約（pending_tier=300）を消さない。
"""
from datetime import datetime, timedelta, timezone

import pytest
from sqlalchemy import select

from app.config import settings
from app.models.billing import Entitlement, InviteTicket, Subscription
from app.models.user import User
from app.services import billing
from app.services import entitlements as ent
from app.services import referrals
from app.utils.security import hash_password


class FakeStripe:
    """Stripe の代わり。subscription の GET/POST だけを返す（外部に触れない）。"""

    def __init__(self) -> None:
        self.subs: dict[str, dict] = {}
        self.calls: list[tuple[str, str, dict | None]] = []

    def sub(self, sid: str, customer: str, price: str, end_ts: int, uid: int) -> dict:
        s = {
            "id": sid,
            "customer": customer,
            "status": "active",
            "cancel_at_period_end": False,
            "current_period_end": end_ts,
            "metadata": {"user_id": str(uid)},
            "items": {"data": [{"id": "si_1", "price": {"id": price}}]},
        }
        self.subs[sid] = s
        return s

    async def request(self, method: str, path: str, data: dict | None = None) -> tuple[int, dict]:
        self.calls.append((method, path, data))
        if path.startswith("/subscriptions/"):
            s = self.subs[path.split("/")[2]]
            if method == "POST":
                if data and "items" in data:
                    s["items"]["data"][0]["price"]["id"] = data["items"][0]["price"]
                if data and "trial_end" in data:
                    s["current_period_end"] = int(data["trial_end"])
                    s["status"] = "trialing"
            return 200, s
        return 404, {}


@pytest.fixture
def stripe(monkeypatch):
    for key, value in {
        "BILLING_ENABLED": True,
        "STRIPE_SECRET_KEY": "example-sk-test",
        "STRIPE_PRICE_300": "example-price-300",
        "STRIPE_PRICE_500": "example-price-500",
    }.items():
        monkeypatch.setattr(settings, key, value)
    fake = FakeStripe()
    monkeypatch.setattr(billing, "_request", fake.request)
    return fake


async def _user(db) -> User:
    user = User(
        email="example-ticket@example.com",
        password_hash=hash_password("example-password"),
        is_active=True,
        email_verified_at=datetime.now(timezone.utc),
    )
    db.add(user)
    await db.commit()
    await db.refresh(user)
    return user


async def _pending_downgrade(db, user: User, stripe: FakeStripe, days: int = 20) -> datetime:
    """500 の契約から 300 への下げを出し、pending_tier=300 の状態にする。元の期間の終わりを返す。"""
    now = datetime.now(timezone.utc)
    end = (now + timedelta(days=days)).replace(microsecond=0)
    stripe.sub("sub_1", "cus_1", "example-price-500", int(end.timestamp()), user.id)
    db.add(Subscription(
        user_id=user.id,
        provider="stripe",
        customer_id="cus_1",
        subscription_id="sub_1",
        price="example-price-500",
        tier=500,
        status="active",
        current_period_end=end,
    ))
    await db.commit()

    row = await billing.change_plan(db, user, 300)
    assert row.tier == 500
    assert row.pending_tier == 300
    return end


async def _add_ticket(db, user: User) -> None:
    db.add(InviteTicket(user_id=user.id))
    await db.commit()


async def test_ticket_use_with_pending_downgrade_keeps_tier_500_immediately(db_session, stripe):
    user = await _user(db_session)
    await _pending_downgrade(db_session, user, stripe)
    await _add_ticket(db_session, user)
    assert await ent.tier_of(db_session, user) == 500

    await referrals.use_ticket(db_session, user)

    assert await ent.tier_of(db_session, user) == 500


async def test_ticket_use_with_pending_downgrade_keeps_500_until_original_period_end(db_session, stripe):
    user = await _user(db_session)
    end = await _pending_downgrade(db_session, user, stripe, days=20)
    await _add_ticket(db_session, user)

    await referrals.use_ticket(db_session, user)

    assert await ent.tier_of(db_session, user, end - timedelta(hours=1)) == 500


async def test_ticket_use_with_pending_downgrade_keeps_subscription_500_until_period_end(db_session, stripe):
    user = await _user(db_session)
    end = await _pending_downgrade(db_session, user, stripe, days=20)
    await _add_ticket(db_session, user)

    await referrals.use_ticket(db_session, user)

    rows = (await db_session.execute(select(Entitlement).where(
        Entitlement.user_id == user.id,
        Entitlement.source == "subscription",
        Entitlement.tier == 500,
    ))).scalars().all()
    assert any(e.ends_at is not None and e.ends_at.replace(tzinfo=timezone.utc) >= end for e in rows)


async def test_ticket_use_with_pending_downgrade_keeps_downgrade_pending(db_session, stripe):
    user = await _user(db_session)
    await _pending_downgrade(db_session, user, stripe)
    await _add_ticket(db_session, user)

    await referrals.use_ticket(db_session, user)

    row = await billing.sub_row(db_session, user.id)
    await db_session.refresh(row)
    assert row.tier == 500
    assert row.pending_tier == 300
