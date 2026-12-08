"""サイト管理の利用状況（#379）: 引いた回数・容量・プランの表示と申し込み。

日の区切りは日本時間。期間は from の 0 時から to の次の日の 0 時まで。
ログインなしの端末の持ち主（ゲスト、#389）はアカウントではないので、人数にも引いた回数にも数えない。
BILLING_ENABLED が false の設置では、プランまわりの数は数えず 0 を返す。
"""
from datetime import date, datetime, time, timedelta, timezone

from sqlalchemy import func, select
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.dialects.sqlite import insert as sqlite_insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.billing import BillingEvent
from app.models.file import File
from app.models.gacha import GachaSet
from app.models.page_view import PageViewDaily
from app.models.project import Project
from app.models.user import User
from app.services import roll_store
from app.services.entitlements import billing_enabled, plan_quota_bytes, quota_for, tiers_of

JST = timezone(timedelta(hours=9))
PLAN, CHECKOUT = "plan", "checkout"
CHECKOUT_DONE = "checkout.session.completed"  # routers/billing.py の HANDLED と同じ名前


def today() -> date:
    return datetime.now(JST).date()


def bounds(start: date, end: date) -> tuple[datetime, datetime]:
    """UTC にそろえる（SQLite は時刻を時差なしの文字で比べるため）。"""
    lo = datetime.combine(start, time(), JST).astimezone(timezone.utc)
    hi = datetime.combine(end + timedelta(days=1), time(), JST).astimezone(timezone.utc)
    return lo, hi


async def add_view(db: AsyncSession, page: str) -> None:
    """今日の行に 1 足す（無ければ作る）。同時に来ても数え落とさないよう 1 文で。"""
    insert = pg_insert if db.get_bind().dialect.name == "postgresql" else sqlite_insert
    stmt = insert(PageViewDaily).values(page=page, day=today(), count=1)
    await db.execute(stmt.on_conflict_do_update(index_elements=["page", "day"], set_={"count": PageViewDaily.count + 1}))
    await db.commit()


async def _storage(db: AsyncSession) -> dict:
    users = (await db.execute(select(User.id, User.storage_quota_bytes).where(User.is_guest.is_(False)))).all()
    used = {int(u): int(b) for u, b in (await db.execute(
        select(File.uploaded_by, func.coalesce(func.sum(File.file_size), 0))
        .where(File.file_type == "file").group_by(File.uploaded_by))).all()}
    tiers = await tiers_of(db, [u for u, _ in users])
    free = plan_quota_bytes(0)
    ratio = {"under_50": 0, "under_80": 0, "upto_100": 0, "over_100": 0}
    unlimited = over_free = 0
    for uid, base in users:
        b = used.get(uid, 0)
        if b > free:
            over_free += 1
        q = quota_for(base, tiers.get(uid, 0))
        if q is None:
            unlimited += 1
        elif b * 2 < q:
            ratio["under_50"] += 1
        elif b * 5 < q * 4:
            ratio["under_80"] += 1
        elif b <= q:
            ratio["upto_100"] += 1
        else:
            ratio["over_100"] += 1
    return {"used_bytes": sum(used.values()), "users": len(users), "unlimited": unlimited, "ratio": ratio,
            "over_free": over_free, "free_quota_bytes": free}


async def _plan(db: AsyncSession, start: date, end: date, lo: datetime, hi: datetime) -> dict:
    if not billing_enabled():
        return {"views": 0, "checkout_started": 0, "checkout_completed": 0}
    views = dict((await db.execute(
        select(PageViewDaily.page, func.sum(PageViewDaily.count))
        .where(PageViewDaily.day >= start, PageViewDaily.day <= end).group_by(PageViewDaily.page))).all())
    done = await db.scalar(select(func.count(BillingEvent.id)).where(
        BillingEvent.type == CHECKOUT_DONE, BillingEvent.received_at >= lo, BillingEvent.received_at < hi))
    return {"views": int(views.get(PLAN) or 0), "checkout_started": int(views.get(CHECKOUT) or 0),
            "checkout_completed": int(done or 0)}


async def usage(db: AsyncSession, start: date, end: date) -> dict:
    lo, hi = bounds(start, end)
    guest_sets = (select(GachaSet.id).join(Project, Project.id == GachaSet.project_id)
                  .join(User, User.id == Project.created_by).where(User.is_guest.is_(True)))
    draws, rolls = await roll_store.draw_totals(db, lambda L: L.c.rolled_at >= lo, lambda L: L.c.rolled_at < hi,
                                                lambda L: L.c.gacha_set_id.not_in(guest_sets))
    return {
        "from": start.isoformat(), "to": end.isoformat(),
        "draws": {"draws": draws, "rolls": rolls},
        "storage": await _storage(db),
        "plan": await _plan(db, start, end, lo, hi),
    }
