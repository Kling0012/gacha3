"""有料化の土台（2026-11-24 設計案 v13）: フラグ無しなら今と 1 バイトも変わらない（k2・k7）、
フラグありならプランの合計の容量（2026-11-28 から 無料 1GB・300 は 3GB・500 は 5GB）。"""
from datetime import datetime, timedelta, timezone

import pytest
from fastapi import HTTPException

from app.config import settings
from app.models.billing import Entitlement
from app.models.file import File
from app.services import entitlements as ent
from app.services.file_upload import check_storage_quota

MB = 1024 * 1024


@pytest.fixture
def billing_on(monkeypatch):
    monkeypatch.setattr(settings, "BILLING_ENABLED", True)


async def _grant(db, user, tier, days=14, start_delta=-1):
    now = datetime.now(timezone.utc)
    db.add(Entitlement(user_id=user.id, tier=tier, source="admin",
                       starts_at=now + timedelta(days=start_delta),
                       ends_at=None if days is None else now + timedelta(days=days)))
    await db.commit()


async def _fill(db, user, size):
    db.add(File(owner_id=user.id, project_id=None, filename="a.png", original_name="a.png", file_path="x", file_size=size,
                mime_type="image/png", uploaded_by=user.id, file_type="file"))
    await db.commit()


async def test_flag_off_tier_is_zero_even_with_entitlement(db_session, test_user):
    await _grant(db_session, test_user, 500)
    assert await ent.tier_of(db_session, test_user) == 0
    assert await ent.enabled_slots(db_session, test_user) is None  # 枠は効かない


async def test_flag_off_quota_is_free_total(db_session, test_user):
    # 2026-11-28 から無料の合計は 1GB。フラグ無しなら権利があっても無料の合計のまま
    test_user.storage_quota_bytes = 100 * MB
    await db_session.commit()
    await _grant(db_session, test_user, 500)
    await _fill(db_session, test_user, 1024 * MB)
    with pytest.raises(HTTPException) as e:
        await check_storage_quota(db_session, test_user.id, 1)
    assert e.value.status_code == 413


async def test_flag_on_quota_is_plan_total(db_session, test_user, billing_on):
    test_user.storage_quota_bytes = 100 * MB
    await db_session.commit()
    await _fill(db_session, test_user, 1024 * MB)
    with pytest.raises(HTTPException):
        await check_storage_quota(db_session, test_user.id, 1)
    await _grant(db_session, test_user, 300)
    await check_storage_quota(db_session, test_user.id, 2048 * MB)  # 合計 3GB
    with pytest.raises(HTTPException):
        await check_storage_quota(db_session, test_user.id, 2048 * MB + 1)


async def test_unlimited_stays_unlimited(db_session, test_user, billing_on):
    test_user.storage_quota_bytes = None
    await db_session.commit()
    await _grant(db_session, test_user, 500)
    assert await ent.effective_quota(db_session, test_user) is None


async def test_expired_and_future_entitlements_ignored(db_session, test_user, billing_on):
    now = datetime.now(timezone.utc)
    db_session.add(Entitlement(user_id=test_user.id, tier=500, source="ticket",
                               starts_at=now - timedelta(days=20), ends_at=now - timedelta(days=6)))
    db_session.add(Entitlement(user_id=test_user.id, tier=500, source="ticket",
                               starts_at=now + timedelta(days=1), ends_at=now + timedelta(days=15)))
    await db_session.commit()
    assert await ent.tier_of(db_session, test_user) == 0
    await _grant(db_session, test_user, 300, days=None)
    assert await ent.tier_of(db_session, test_user) == 300
    assert await ent.enabled_slots(db_session, test_user) == 3


async def test_highest_tier_wins(db_session, test_user, billing_on):
    await _grant(db_session, test_user, 300)
    await _grant(db_session, test_user, 500)
    s = await ent.plan_summary(db_session, test_user)
    assert s["tier"] == 500 and s["discord_slots"] == 5 and s["can_upload_design"] and s["ads_hidden"]


async def test_features_default_all_off(client):
    r = await client.get("/api/features")
    assert r.status_code == 200
    f = r.json()
    assert f["billing"] is False and f["checkout"] is False and f["passkey"] is False
    assert f["oauth"] == {"google": False, "discord": False, "x": False}


async def test_me_plan_free(client, test_user_token):
    r = await client.get("/api/me/plan", headers={"Authorization": f"Bearer {test_user_token}"})
    assert r.status_code == 200
    assert r.json()["tier"] == 0 and r.json()["billing"] is False
