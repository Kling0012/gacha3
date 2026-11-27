"""プロジェクトのダッシュボード（設計案 6 章「ページは減らさない」のダッシュボード）。数だけを返す。"""
from datetime import datetime, timedelta, timezone
from decimal import ROUND_HALF_UP, Decimal
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Query, status
from pydantic import BaseModel, Field
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.database import get_db
from app.models.file import File
from app.models.gacha import GachaPrize, GachaSet
from app.services import roll_store
from app.models.target import Target
from app.models.user import User
from app.routers.auth import get_current_user
from app.services.project import is_project_owner, touch_project_used
from app.services.file_upload import in_library_of

router = APIRouter()


@router.get("/projects/{pid}/dashboard")
async def dashboard(pid: int, tz_offset_min: int = Query(540, ge=-840, le=840), user: User = Depends(get_current_user), db: AsyncSession = Depends(get_db)):
    """tz_offset_min: 「今日」を決める端末の時差（分、既定は日本）。"""
    if not await is_project_owner(db, user.id, pid):
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="この操作にはプロジェクトオーナー権限が必要です")
    await touch_project_used(db, pid)
    sets = dict((await db.execute(select(GachaSet.status, func.count(GachaSet.id)).where(GachaSet.project_id == pid).group_by(GachaSet.status))).all())
    tz = timezone(timedelta(minutes=tz_offset_min))
    start = datetime.now(tz).replace(hour=0, minute=0, second=0, microsecond=0).astimezone(timezone.utc)
    L = roll_store.lines()
    rolls = select(roll_store.total(L)).join(GachaSet, GachaSet.id == L.c.gacha_set_id).where(GachaSet.project_id == pid)
    targets = (await db.execute(select(Target.id, Target.receive_last_opened_at).where(Target.project_id == pid, Target.is_archived == False))).all()  # noqa: E712
    last = dict((await db.execute(select(L.c.target_id, func.max(L.c.rolled_at)).join(Target, Target.id == L.c.target_id)
                                  .where(Target.project_id == pid).group_by(L.c.target_id))).all())

    def _aware(d):
        return d.replace(tzinfo=timezone.utc) if d is not None and d.tzinfo is None else d
    unopened = sum(1 for tid, opened in targets if last.get(tid) is not None and (opened is None or _aware(opened) < _aware(last[tid])))
    files = (await db.execute(select(func.count(File.id), func.coalesce(func.sum(File.file_size), 0),
                                     func.count(File.id).filter(File.stock_quantity == 0)).where(in_library_of(pid)))).one()
    pt_total = int(await db.scalar(select(func.coalesce(func.sum(L.c.pt_spent), 0)).join(GachaSet, GachaSet.id == L.c.gacha_set_id).where(GachaSet.project_id == pid)) or 0)
    return {
        "sets": {k: int(v) for k, v in sets.items()},
        "listeners": len(targets),
        "unopened": unopened,
        "files": int(files[0]), "file_bytes": int(files[1]), "out_of_stock": int(files[2]),
        "rolls_total": int(await db.scalar(rolls) or 0),
        "rolls_today": int(await db.scalar(rolls.where(L.c.rolled_at >= start)) or 0),
        "pt_total": pt_total,
        "cost": await _cost(db, pid, pt_total, user.pt_yen_rate),
    }


async def _cost(db: AsyncSession, pid: int, pt_total: int, rate: Optional[Decimal]):
    """発注原価と利益（B-6）。ライブラリに原価を 1 つも入れていなければ None（画面に行を出さない）。
    原価は今の値 × 出た個数（引いた時点の原価は残していない）。売上は引いた pt × 1pt の円。"""
    if not await db.scalar(select(File.id).where(in_library_of(pid), File.cost_yen.isnot(None)).limit(1)):
        return None
    L = roll_store.lines(cols=("gacha_set_id", "gacha_prize_id"))
    cost = int(await db.scalar(
        select(func.coalesce(func.sum(L.c.n * File.cost_yen), 0)).select_from(L)
        .join(GachaSet, GachaSet.id == L.c.gacha_set_id).join(GachaPrize, GachaPrize.id == L.c.gacha_prize_id)
        .join(File, File.id == GachaPrize.file_id).where(GachaSet.project_id == pid, File.cost_yen.isnot(None))) or 0)
    out = {"cost_yen": cost, "pt_yen_rate": None, "sales_yen": None, "profit_yen": None, "margin": None}
    if rate is None:
        return out
    sales = int((Decimal(pt_total) * Decimal(rate)).quantize(Decimal(1), rounding=ROUND_HALF_UP))
    out.update(pt_yen_rate=float(rate), sales_yen=sales, profit_yen=sales - cost,
               margin=round((sales - cost) / sales, 4) if sales else None)
    return out


class PtYenRate(BaseModel):
    pt_yen_rate: Optional[Decimal] = Field(None, gt=0, le=1000, max_digits=10, decimal_places=4)


@router.patch("/me/pt-yen-rate")
async def set_pt_yen_rate(data: PtYenRate, user: User = Depends(get_current_user), db: AsyncSession = Depends(get_db)):
    """1pt を何円とみなすか（配信者ごとに 1 つ）。null で利益率を出さない状態に戻す。"""
    user.pt_yen_rate = data.pt_yen_rate
    await db.commit()
    return {"pt_yen_rate": None if data.pt_yen_rate is None else float(data.pt_yen_rate)}
