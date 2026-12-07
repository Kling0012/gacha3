"""サイト管理の利用状況（#379）: 引いた回数・容量・プランの表示と申し込み、/plan の表示の数え。"""
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest
import sqlalchemy as sa
from sqlalchemy import select

from app.config import settings
from app.models.billing import BillingEvent, Entitlement
from app.models.file import File
from app.models.gacha import DrawMode, GachaDraw, GachaPrize, GachaRoll, GachaSet, GachaSetStatus
from app.models.user import User
from app.services import roll_store
from app.utils.security import hash_password
from tests.test_paid_stripe_20261124 import stripe  # noqa: F401  Stripe の差し替え

URL = "/api/auth/admin/stats/usage"
VIEW = "/api/metrics/plan-view"
GB = 1024 ** 3
JST = timezone(timedelta(hours=9))


def _h(t):
    return {"Authorization": f"Bearer {t}"}


def _today():
    return datetime.now(JST).date()


@pytest.fixture
def billing_on(monkeypatch):
    monkeypatch.setattr(settings, "BILLING_ENABLED", True)


async def _set(db, project):
    gs = GachaSet(project_id=project.id, name="集計", draw_mode=DrawMode.REPEATABLE.value, status=GachaSetStatus.ACTIVE.value)
    db.add(gs)
    await db.flush()
    p = GachaPrize(gacha_set_id=gs.id, file_id=None, name="A", weight=1)
    db.add(p)
    await db.flush()
    return gs, p


async def _new(db, gs, target, p, n, at):
    rolls = [{"gacha_prize_id": p.id, "roll_number": i + 1} for i in range(n)]
    return await roll_store.write_draw(db, gacha_set_id=gs.id, target_id=target.id, rolls=rolls, created_at=at)


def _old(db, gs, target, p, n, at, draw_id=None, voided=False):
    for i in range(n):
        db.add(GachaRoll(gacha_set_id=gs.id, target_id=target.id, gacha_prize_id=p.id, roll_number=i + 1, rolled_at=at,
                         draw_id=draw_id, voided_at=at if voided else None))


async def _mixed(db, project, target):
    now = datetime.now(timezone.utc)
    long_ago = now - timedelta(days=40)
    gs, p = await _set(db, project)
    await _new(db, gs, target, p, 3, now)                       # 新しい形: 1 回 3 連
    _old(db, gs, target, p, 2, now)                             # 古い形・引きの行なし: 同じ時刻の束で 1 回 2 連
    _old(db, gs, target, p, 1, now - timedelta(minutes=5))      # 古い形・別の時刻: 1 回 1 連
    d = GachaDraw(gacha_set_id=gs.id, target_id=target.id, created_at=now)
    db.add(d)
    await db.flush()
    _old(db, gs, target, p, 2, now, draw_id=d.id)               # 古い形・引きの行あり: 1 回 2 連
    voided = await _new(db, gs, target, p, 5, now)              # 取り消した引き: 数えない
    voided.voided_at = now
    _old(db, gs, target, p, 1, now - timedelta(minutes=9), voided=True)  # 取り消した古い 1 連: 数えない
    await _new(db, gs, target, p, 4, long_ago)                  # 期間の外
    await db.commit()


async def test_only_super_admin(client, test_user_token):
    assert (await client.get(URL, headers=_h(test_user_token))).status_code == 403


async def test_draws_mix_new_old_and_voided(client, db_session, super_admin_token, test_project, test_target):
    await _mixed(db_session, test_project, test_target)
    r = await client.get(URL, headers=_h(super_admin_token))
    assert r.status_code == 200
    body = r.json()
    assert body["draws"] == {"draws": 4, "rolls": 8}
    assert body["to"] == _today().isoformat()
    assert body["from"] == (_today() - timedelta(days=29)).isoformat()


async def test_draws_period_from_to(client, db_session, super_admin_token, test_project, test_target):
    await _mixed(db_session, test_project, test_target)
    day = (datetime.now(timezone.utc) - timedelta(days=40)).astimezone(JST).date().isoformat()
    r = await client.get(URL, params={"from": day, "to": day}, headers=_h(super_admin_token))
    assert r.json()["draws"] == {"draws": 1, "rolls": 4}


@pytest.mark.parametrize("q", [
    {"from": "2026-12-07", "to": "2026-12-01"},  # 始めが終わりより後
    {"from": "0001-01-01", "to": "0001-01-02"},  # 時差の計算で溢れる日付
    {"from": "2026-12-01", "to": "9999-12-31"},
    {"to": "0001-01-10"},  # 始めを省くと 29 日前を引く所で溢れる
])
async def test_bad_period_is_422(client, super_admin_token, q):
    r = await client.get(URL, params=q, headers=_h(super_admin_token))
    assert r.status_code == 422


async def _user(db, name, quota, used):
    u = User(email=f"{name}@example.com", password_hash=hash_password("example-pass"), username=name, is_active=True,
             storage_quota_bytes=quota)
    db.add(u)
    await db.flush()
    if used:
        db.add(File(owner_id=u.id, uploaded_by=u.id, filename=f"{name}.png", original_name=f"{name}.png", file_path=f"/x/{name}",
                    file_size=used, file_type="file"))
    db.add(File(owner_id=u.id, uploaded_by=u.id, filename="text_entry", original_name="t", file_path="", file_size=0, file_type="text"))
    return u


async def _storage_users(db):
    await _user(db, "low", GB, GB // 5)              # 20%
    await _user(db, "mid", GB, GB * 6 // 10)         # 60%
    await _user(db, "high", GB, GB * 9 // 10)        # 90%
    over = await _user(db, "over", GB, GB * 3 // 2)  # 150%、無料の枠を超える
    await _user(db, "free", None, 2 * GB)            # 無制限、無料の枠を超える
    await db.commit()
    return over


async def test_storage_distribution(client, db_session, super_admin_token):
    await _storage_users(db_session)
    s = (await client.get(URL, headers=_h(super_admin_token))).json()["storage"]
    assert s["used_bytes"] == GB // 5 + GB * 6 // 10 + GB * 9 // 10 + GB * 3 // 2 + 2 * GB
    assert s["ratio"] == {"under_50": 1, "under_80": 1, "upto_100": 1, "over_100": 1}
    assert s["unlimited"] == 2  # free と管理者（容量の指定なし）
    assert s["over_free"] == 2
    assert s["users"] == 6
    assert s["free_quota_bytes"] == settings.DEFAULT_STORAGE_QUOTA_BYTES


async def test_storage_uses_plan_quota(client, db_session, super_admin_token, billing_on):
    over = await _storage_users(db_session)
    db_session.add(Entitlement(user_id=over.id, tier=500, source="admin", starts_at=datetime.now(timezone.utc) - timedelta(days=1)))
    await db_session.commit()
    s = (await client.get(URL, headers=_h(super_admin_token))).json()["storage"]
    assert s["ratio"] == {"under_50": 2, "under_80": 1, "upto_100": 1, "over_100": 0}
    assert s["over_free"] == 2  # 無料の枠は 1GB のまま


async def _plan_data(db):
    from app.models.page_view import PageViewDaily
    today = _today()
    old = datetime.now(timezone.utc) - timedelta(days=40)
    db.add_all([
        PageViewDaily(page="plan", day=today, count=5),
        PageViewDaily(page="plan", day=today - timedelta(days=40), count=7),
        PageViewDaily(page="checkout", day=today, count=3),
        BillingEvent(event_id="evt_a", type="checkout.session.completed"),
        BillingEvent(event_id="evt_b", type="checkout.session.completed"),
        BillingEvent(event_id="evt_c", type="checkout.session.completed", received_at=old),
        BillingEvent(event_id="evt_d", type="invoice.paid"),
    ])
    await db.commit()


async def test_plan_counts(client, db_session, super_admin_token, billing_on):
    await _plan_data(db_session)
    p = (await client.get(URL, headers=_h(super_admin_token))).json()["plan"]
    assert p == {"views": 5, "checkout_started": 3, "checkout_completed": 2}


async def test_plan_counts_zero_when_billing_off(client, db_session, super_admin_token):
    await _plan_data(db_session)
    p = (await client.get(URL, headers=_h(super_admin_token))).json()["plan"]
    assert p == {"views": 0, "checkout_started": 0, "checkout_completed": 0}


async def _views(db):
    from app.models.page_view import PageViewDaily
    db.expire_all()
    return [(v.page, v.day, v.count) for v in (await db.scalars(select(PageViewDaily))).all()]


async def test_plan_view_adds_to_one_row_a_day(client, db_session, billing_on, test_user_token):
    assert (await client.post(VIEW)).status_code == 204
    assert (await client.post(VIEW, headers=_h(test_user_token))).status_code == 204
    assert await _views(db_session) == [("plan", _today(), 2)]


async def test_plan_view_noop_when_billing_off(client, db_session):
    r = await client.post(VIEW)
    assert r.status_code == 204
    assert await _views(db_session) == []


async def test_checkout_start_is_counted(client, db_session, stripe, test_user_token):  # noqa: F811
    r = await client.post("/api/billing/checkout", headers=_h(test_user_token), json={"tier": 300})
    assert r.status_code == 200 and r.json()["url"]
    assert await _views(db_session) == [("checkout", _today(), 1)]


def test_migration_by_revision():
    from alembic.config import Config
    from alembic.migration import MigrationContext
    from alembic.operations import Operations
    from alembic.script import ScriptDirectory
    backend = Path(__file__).resolve().parents[1]
    cfg = Config(str(backend / "alembic.ini"))
    cfg.set_main_option("script_location", str(backend / "alembic"))
    mig = ScriptDirectory.from_config(cfg).get_revision("page_view_daily_001").module
    eng = sa.create_engine("sqlite://")
    with eng.begin() as c:
        with Operations.context(MigrationContext.configure(c)):
            mig.upgrade()
        insp = sa.inspect(c)
        assert insp.get_pk_constraint("page_view_daily")["constrained_columns"] == ["page", "day"]
        assert {col["name"] for col in insp.get_columns("page_view_daily")} == {"page", "day", "count"}
    with eng.begin() as c:
        with Operations.context(MigrationContext.configure(c)):
            mig.downgrade()
        assert "page_view_daily" not in sa.inspect(c).get_table_names()
