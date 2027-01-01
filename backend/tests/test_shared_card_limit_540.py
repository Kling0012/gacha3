"""#540: 共有カード（/api/shared-cards）は 1 人 50 枚まで（期限内の物だけ数える）。超えたら 409 で断り、ファイルは保存しない。
古い物を黙って消して入れ替えることはしない（持ち主の決定）。"""
import os
import secrets
from datetime import datetime, timedelta, timezone

from sqlalchemy import func, select

from app.config import settings
from app.models.billing import SharedCard
from tests.test_paid_card_20261124 import H, billing_on, png  # noqa: F401


async def _add_cards(db, user_id, n, *, expired=False):
    now = datetime.now(timezone.utc)
    exp = now - timedelta(days=1) if expired else now + timedelta(days=30)
    for _ in range(n):
        db.add(SharedCard(id=secrets.token_urlsafe(12), user_id=user_id, file_path="/nonexistent/x.png", created_at=now, expires_at=exp))
    await db.commit()


def _files():
    d = os.path.join(settings.UPLOAD_DIR, "shared")
    return sorted(os.listdir(d)) if os.path.isdir(d) else []


async def _post(client, token):
    return await client.post("/api/shared-cards", headers=H(token), files={"file": ("c.png", png(), "image/png")})


async def test_limit_is_50_in_settings():
    assert settings.SHARED_CARD_MAX_PER_USER == 50


async def test_refuses_over_limit_without_saving(client, test_user, test_user_token, db_session, billing_on):  # noqa: F811
    uid = test_user.id
    await _add_cards(db_session, uid, settings.SHARED_CARD_MAX_PER_USER - 1)
    assert (await _post(client, test_user_token)).status_code == 201  # 上限まではこれまでどおり作れる
    before = _files()
    r = await _post(client, test_user_token)
    assert r.status_code == 409, r.text
    assert "50 枚" in r.json()["detail"] and "期限" in r.json()["detail"]
    assert _files() == before  # ファイルは保存しない
    n = await db_session.scalar(select(func.count()).select_from(SharedCard).where(SharedCard.user_id == uid))
    assert n == settings.SHARED_CARD_MAX_PER_USER  # 古い物を消して入れ替えない


async def test_expired_cards_do_not_count(client, test_user, test_user_token, db_session, billing_on):  # noqa: F811
    uid = test_user.id
    await _add_cards(db_session, uid, settings.SHARED_CARD_MAX_PER_USER - 1)
    await _add_cards(db_session, uid, 5, expired=True)
    assert (await _post(client, test_user_token)).status_code == 201


async def test_limit_is_per_user(client, test_user, test_user_token, test_other_user_token, db_session, billing_on):  # noqa: F811
    await _add_cards(db_session, test_user.id, settings.SHARED_CARD_MAX_PER_USER)
    assert (await _post(client, test_user_token)).status_code == 409
    assert (await _post(client, test_other_user_token)).status_code == 201
