"""配信予定の回の展開（#391）。

回の開始は、予定の timezone の現地の日付と時刻。終了の時刻が開始以下なら翌日に終わる（同じなら 24 時間）。
next_public_stream は受け取りページの配信者欄（#390）が使う。
"""
from datetime import date, datetime, timedelta
from zoneinfo import ZoneInfo

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.schedule import StreamSchedule

SCAN_DAYS = 400  # next_public_stream が毎週の予定の先を見る日数


async def schedules_of(db: AsyncSession, user_id: int) -> list[StreamSchedule]:
    return (await db.execute(
        select(StreamSchedule).where(StreamSchedule.user_id == user_id).order_by(StreamSchedule.id)
    )).scalars().all()


def _has_on(row: StreamSchedule, d: date) -> bool:
    """d がこの予定の回の日か。休む日はここでは見ない。"""
    if row.kind == "once":
        return d == row.date
    return row.starts_on <= d <= (row.ends_on or date.max) and d.weekday() in row.weekdays


def _occurrence(row: StreamSchedule, d: date, skipped: bool) -> dict:
    tz = ZoneInfo(row.timezone)
    end_date = d + timedelta(days=1) if row.end_time <= row.start_time else d
    return {"schedule_id": row.id, "title": row.title, "kind": row.kind, "date": d.isoformat(),
            "starts_at": datetime.combine(d, row.start_time, tzinfo=tz),
            "ends_at": datetime.combine(end_date, row.end_time, tzinfo=tz),
            "is_public": row.is_public, "skipped": skipped}


async def occurrences(db: AsyncSession, user_id: int, start: datetime, end: datetime, public_only: bool) -> list[dict]:
    """期間 [start, end)（時差つき）と重なる回を開始の順で返す。
    public_only は非公開と休む日の回を除く。そうでなければ全部で、休む日は skipped が True。"""
    out = []
    for row in await schedules_of(db, user_id):
        if public_only and not row.is_public:
            continue
        tz = ZoneInfo(row.timezone)
        skips = set(row.skip_dates or [])
        # 日をまたぐ回があるので、start の現地の日付の前日から回す
        d = start.astimezone(tz).date() - timedelta(days=1)
        last = end.astimezone(tz).date()
        while d <= last:
            skipped = d.isoformat() in skips
            if _has_on(row, d) and not (public_only and skipped):
                occ = _occurrence(row, d, skipped)
                if occ["starts_at"] < end and occ["ends_at"] > start:
                    out.append(occ)
            d += timedelta(days=1)
    return sorted(out, key=lambda o: (o["starts_at"], o["schedule_id"]))


async def next_public_stream(db: AsyncSession, user_id: int, now: datetime) -> dict | None:
    """公開の回（休む日を除く）のうち、終了が now より後で開始が一番早い物。配信中も含む。
    戻り値は {"title", "starts_at", "ends_at"}（時差つきの datetime）。"""
    best = None
    for row in await schedules_of(db, user_id):
        if not row.is_public:
            continue
        if row.kind == "once":
            days = [row.date]
        else:
            # 前日から日をまたいで配信中の回があるので、昨日から見る
            first = max(now.astimezone(ZoneInfo(row.timezone)).date() - timedelta(days=1), row.starts_on)
            days = (first + timedelta(days=i) for i in range(SCAN_DAYS))
        skips = set(row.skip_dates or [])
        for d in days:
            if not _has_on(row, d) or d.isoformat() in skips:
                continue
            occ = _occurrence(row, d, False)
            if occ["ends_at"] > now:  # 終わった回は飛ばして次の日を見る
                if best is None or occ["starts_at"] < best["starts_at"]:
                    best = occ
                break
    if best is None:
        return None
    return {key: best[key] for key in ("title", "starts_at", "ends_at")}
