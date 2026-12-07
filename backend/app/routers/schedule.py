"""配信予定の口（#391）。ログインが必須で本人の物だけ。他人の予定の id は 404（存在を漏らさない）。

GET/POST    /api/schedules                  一覧（id 順）・追加
PUT/DELETE  /api/schedules/{id}             全部の置き換え（skip_dates は入力に無ければそのまま）・削除
GET         /api/schedules/occurrences      期間と重なる回（予定の timezone の時差つき ISO）
POST        /api/schedules/{id}/skips       休む日を足す
DELETE      /api/schedules/{id}/skips/{日}  休む日を外す
"""
from datetime import date, datetime, time, timedelta
from typing import Annotated, Literal
from zoneinfo import ZoneInfo

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel, Field, StringConstraints
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.database import get_db
from app.models.schedule import StreamSchedule
from app.models.user import User
from app.routers.auth import get_current_user
from app.services import schedule as schedule_service

router = APIRouter()

MAX_SCHEDULES = 100        # 1 人の上限
MAX_SKIPS = 1000           # 1 つの予定の休む日の上限
MAX_PERIOD_DAYS = 62       # 回の一覧の期間の上限
YEARS = range(2000, 3000)  # 受け付ける年。端の日付は展開の日の足し引きであふれる

Day = date  # 下の項目名 date が型の名前を隠すので別名
Title = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=100)]
HHMM = Annotated[str, StringConstraints(pattern=r"^([01][0-9]|2[0-3]):[0-5][0-9]$")]


class ScheduleIn(BaseModel):
    title: Title
    kind: Literal["once", "weekly"]
    date: Day | None = None
    weekdays: list[Annotated[int, Field(ge=0, le=6)]] = []
    starts_on: Day | None = None
    ends_on: Day | None = None
    start_time: HHMM
    end_time: HHMM
    timezone: str = "Asia/Tokyo"
    is_public: bool = True
    skip_dates: list[Day] | None = None  # 無ければ今の値のまま


class SkipIn(BaseModel):
    date: Day


def _bad(detail: str) -> HTTPException:
    return HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail=detail)


def _skips(days) -> list[str]:
    out = sorted(set(days))
    if len(out) > MAX_SKIPS:
        raise _bad(f"休む日は {MAX_SKIPS} 日までです")
    return out


def _values(data: ScheduleIn) -> dict:
    """入力を確かめて列の値にする。種類で使わない項目は空にする。"""
    weekly = data.kind == "weekly"
    if weekly and not data.weekdays:
        raise _bad("曜日を 1 つ以上選んでください")
    if weekly and data.starts_on is None:
        raise _bad("開始日を指定してください")
    if weekly and data.ends_on and data.ends_on < data.starts_on:
        raise _bad("終了日は開始日以降にしてください")
    if not weekly and data.date is None:
        raise _bad("日付を指定してください")
    if any(d and d.year not in YEARS for d in (data.date, data.starts_on, data.ends_on)):
        raise _bad("日付が正しくありません")
    # 回が 1 つも無い予定は画面に出ず、直すことも消すこともできない。日付の足し算があふれないよう年の確認の後で見る
    if weekly and data.ends_on and not any(
            (data.starts_on + timedelta(days=i)).weekday() in data.weekdays
            for i in range(min(7, (data.ends_on - data.starts_on).days + 1))):
        raise _bad("終了日までに選んだ曜日がありません")
    try:
        ZoneInfo(data.timezone)
    except (KeyError, ValueError):  # ZoneInfoNotFoundError は KeyError
        raise _bad("タイムゾーンが正しくありません")
    values = {
        "title": data.title, "kind": data.kind,
        "date": None if weekly else data.date,
        "weekdays": sorted(set(data.weekdays)) if weekly else [],
        "starts_on": data.starts_on if weekly else None,
        "ends_on": data.ends_on if weekly else None,
        "start_time": time.fromisoformat(data.start_time), "end_time": time.fromisoformat(data.end_time),
        "timezone": data.timezone, "is_public": data.is_public,
    }
    if data.skip_dates is not None:
        values["skip_dates"] = _skips(d.isoformat() for d in data.skip_dates)
    return values


def _out(row: StreamSchedule) -> dict:
    return {"id": row.id, "title": row.title, "kind": row.kind, "date": row.date, "weekdays": row.weekdays or [],
            "starts_on": row.starts_on, "ends_on": row.ends_on,
            "start_time": row.start_time.strftime("%H:%M"), "end_time": row.end_time.strftime("%H:%M"),
            "timezone": row.timezone, "skip_dates": row.skip_dates or [], "is_public": row.is_public,
            "created_at": row.created_at, "updated_at": row.updated_at}


async def _own(db: AsyncSession, user: User, schedule_id: int) -> StreamSchedule:
    row = await db.get(StreamSchedule, schedule_id)
    if row is None or row.user_id != user.id:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="予定が見つかりません")
    return row


async def _save(db: AsyncSession, row: StreamSchedule) -> dict:
    await db.commit()
    await db.refresh(row)
    return _out(row)


@router.get("/schedules")
async def list_schedules(user: User = Depends(get_current_user), db: AsyncSession = Depends(get_db)):
    return {"items": [_out(r) for r in await schedule_service.schedules_of(db, user.id)]}


@router.get("/schedules/occurrences")
async def list_occurrences(start: datetime, end: datetime, user: User = Depends(get_current_user),
                           db: AsyncSession = Depends(get_db)):
    if start.utcoffset() is None or end.utcoffset() is None:
        raise _bad("時差つきの日時を指定してください")
    if start.year not in YEARS or end.year not in YEARS or not timedelta(0) < end - start <= timedelta(days=MAX_PERIOD_DAYS):
        raise _bad(f"期間は開始より後の終了を {MAX_PERIOD_DAYS} 日以内で指定してください")
    return {"items": await schedule_service.occurrences(db, user.id, start, end, public_only=False)}


@router.post("/schedules", status_code=status.HTTP_201_CREATED)
async def create_schedule(data: ScheduleIn, user: User = Depends(get_current_user), db: AsyncSession = Depends(get_db)):
    values = _values(data)
    count = await db.scalar(select(func.count()).select_from(StreamSchedule).where(StreamSchedule.user_id == user.id))
    if count >= MAX_SCHEDULES:
        raise _bad(f"予定は {MAX_SCHEDULES} 件までです")
    row = StreamSchedule(user_id=user.id, **{"skip_dates": [], **values})
    db.add(row)
    return await _save(db, row)


@router.put("/schedules/{schedule_id}")
async def update_schedule(schedule_id: int, data: ScheduleIn, user: User = Depends(get_current_user),
                          db: AsyncSession = Depends(get_db)):
    row = await _own(db, user, schedule_id)
    for key, value in _values(data).items():
        setattr(row, key, value)
    return await _save(db, row)


@router.delete("/schedules/{schedule_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_schedule(schedule_id: int, user: User = Depends(get_current_user), db: AsyncSession = Depends(get_db)):
    await db.delete(await _own(db, user, schedule_id))
    await db.commit()


@router.post("/schedules/{schedule_id}/skips")
async def add_skip(schedule_id: int, data: SkipIn, user: User = Depends(get_current_user),
                   db: AsyncSession = Depends(get_db)):
    row = await _own(db, user, schedule_id)
    row.skip_dates = _skips([*(row.skip_dates or []), data.date.isoformat()])
    return await _save(db, row)


@router.delete("/schedules/{schedule_id}/skips/{skip_date}")
async def remove_skip(schedule_id: int, skip_date: date, user: User = Depends(get_current_user),
                      db: AsyncSession = Depends(get_db)):
    row = await _own(db, user, schedule_id)
    row.skip_dates = [d for d in (row.skip_dates or []) if d != skip_date.isoformat()]
    return await _save(db, row)
