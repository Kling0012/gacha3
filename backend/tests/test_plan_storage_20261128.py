"""プランごとの容量（2026-11-28 利用者「無料プランのストレージを 1GB、300 で 3GB、500 で 5GB にしてください」）。

合計の容量として 無料 1GB・300 円 3GB・500 円 5GB。昔の登録で storage_quota_bytes に 100MB が
書かれた人も、値を書き換えずに今のプランの合計になる。NULL（無制限）とサイト管理で広げた値はそのまま。
"""
from datetime import datetime, timedelta, timezone

import pytest
from fastapi import HTTPException

from app.config import settings
from app.models.billing import Entitlement
from app.models.file import File
from app.services import entitlements as ent
from app.services.file_upload import check_storage_quota
from app.utils.security import create_access_token

MB = 1024 * 1024
GB = 1024 * MB


@pytest.fixture
def billing_on(monkeypatch):
    monkeypatch.setattr(settings, "BILLING_ENABLED", True)


async def _grant(db, user, tier):
    now = datetime.now(timezone.utc)
    db.add(Entitlement(user_id=user.id, tier=tier, source="admin",
                       starts_at=now - timedelta(days=1), ends_at=now + timedelta(days=14)))
    await db.commit()


async def _fill(db, user, size):
    db.add(File(owner_id=user.id, project_id=None, filename="a.png", original_name="a.png", file_path="x", file_size=size,
                mime_type="image/png", uploaded_by=user.id, file_type="file"))
    await db.commit()


def test_plan_totals_are_1_3_5_gb():
    assert settings.DEFAULT_STORAGE_QUOTA_BYTES == 1 * GB
    assert ent.plan_quota_bytes(0) == 1 * GB
    assert ent.plan_quota_bytes(300) == 3 * GB
    assert ent.plan_quota_bytes(500) == 5 * GB


def test_quota_for_is_total_not_extra():
    old = 100 * MB  # 昔の登録の既定値
    assert ent.quota_for(old, 0) == 1 * GB
    assert ent.quota_for(old, 300) == 3 * GB
    assert ent.quota_for(old, 500) == 5 * GB
    assert ent.quota_for(None, 500) is None  # 無制限はそのまま
    assert ent.quota_for(10 * GB, 0) == 10 * GB  # 個別に広げた値はそのまま
    assert ent.quota_for(4 * GB, 500) == 5 * GB


async def test_old_100mb_account_gets_1gb_without_billing(db_session, test_user):
    test_user.storage_quota_bytes = 100 * MB
    await db_session.commit()
    await _fill(db_session, test_user, 100 * MB)
    await check_storage_quota(db_session, test_user.id, 900 * MB)  # 合計 1000MB は入る
    await check_storage_quota(db_session, test_user.id, 924 * MB)  # ちょうど 1GB
    with pytest.raises(HTTPException) as e:
        await check_storage_quota(db_session, test_user.id, 924 * MB + 1)
    assert e.value.status_code == 413
    assert test_user.storage_quota_bytes == 100 * MB  # 値は書き換えない


@pytest.mark.parametrize("tier,total", [(0, 1 * GB), (300, 3 * GB), (500, 5 * GB)])
async def test_upload_limit_per_plan(db_session, test_user, billing_on, tier, total):
    test_user.storage_quota_bytes = 100 * MB
    await db_session.commit()
    if tier:
        await _grant(db_session, test_user, tier)
    await _fill(db_session, test_user, total - MB)
    await check_storage_quota(db_session, test_user.id, MB)
    with pytest.raises(HTTPException) as e:
        await check_storage_quota(db_session, test_user.id, MB + 1)
    assert e.value.status_code == 413
    s = await ent.plan_summary(db_session, test_user)
    assert s["tier"] == tier and s["quota_bytes"] == total


async def test_admin_list_shows_effective_quota(client, db_session, test_user, super_admin_token, billing_on):
    test_user.storage_quota_bytes = 100 * MB
    await db_session.commit()
    await _grant(db_session, test_user, 500)
    r = await client.get("/api/auth/admin/users", headers={"Authorization": f"Bearer {super_admin_token}"})
    assert r.status_code == 200
    row = next(u for u in r.json() if u["id"] == test_user.id)
    assert row["storage_quota_bytes"] == 100 * MB
    assert row["quota_bytes"] == 5 * GB
    r = await client.get(f"/api/auth/admin/users/{test_user.id}", headers={"Authorization": f"Bearer {super_admin_token}"})
    assert r.json()["quota_bytes"] == 5 * GB


async def test_plan_endpoint_reports_total(client, db_session, test_user, billing_on):
    test_user.storage_quota_bytes = 100 * MB
    await db_session.commit()
    await _grant(db_session, test_user, 300)
    token = create_access_token({"sub": test_user.id})
    r = await client.get("/api/me/plan", headers={"Authorization": f"Bearer {token}"})
    assert r.status_code == 200, r.text
    assert r.json()["quota_bytes"] == 3 * GB
