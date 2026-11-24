"""受け取りページの ads・theme の欄（2026-11-24 有料化）。足すだけ、300 から広告非表示。"""
from datetime import datetime, timedelta, timezone

import pytest

from app.config import settings
from app.models.billing import Entitlement


async def _grant(db, user, tier):
    now = datetime.now(timezone.utc)
    db.add(Entitlement(user_id=user.id, tier=tier, source="admin", starts_at=now - timedelta(days=1), ends_at=now + timedelta(days=1)))
    await db.commit()


async def test_info_has_ads_true_by_default(client, test_target, test_user, db_session):
    await _grant(db_session, test_user, 500)  # フラグ無しなら効かない
    r = (await client.get(f"/api/download/{test_target.dl_token}/info")).json()
    assert r["ads"] is True and r["theme"] is None


async def test_info_ads_hidden_from_300(client, test_target, test_user, db_session, monkeypatch):
    monkeypatch.setattr(settings, "BILLING_ENABLED", True)
    assert (await client.get(f"/api/download/{test_target.dl_token}/info")).json()["ads"] is True
    await _grant(db_session, test_user, 300)
    assert (await client.get(f"/api/download/{test_target.dl_token}/info")).json()["ads"] is False
