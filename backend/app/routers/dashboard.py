"""プロジェクトのダッシュボード（設計案 6 章「ページは減らさない」のダッシュボード）。数だけを返す。"""
from datetime import datetime, timedelta, timezone

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.database import get_db
from app.models.file import File
from app.models.gacha import GachaRoll, GachaSet
from app.models.target import Target
from app.models.user import User
from app.routers.auth import get_current_user
from app.services.project import is_project_owner
from app.services.file_upload import in_library_of

router = APIRouter()


@router.get("/projects/{pid}/dashboard")
async def dashboard(pid: int, tz_offset_min: int = Query(540, ge=-840, le=840), user: User = Depends(get_current_user), db: AsyncSession = Depends(get_db)):
    """tz_offset_min: 「今日」を決める端末の時差（分、既定は日本）。"""
    if not await is_project_owner(db, user.id, pid):
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="この操作にはプロジェクトオーナー権限が必要です")
    sets = dict((await db.execute(select(GachaSet.status, func.count(GachaSet.id)).where(GachaSet.project_id == pid).group_by(GachaSet.status))).all())
    tz = timezone(timedelta(minutes=tz_offset_min))
    start = datetime.now(tz).replace(hour=0, minute=0, second=0, microsecond=0).astimezone(timezone.utc)
    rolls = select(func.count(GachaRoll.id)).join(GachaSet, GachaSet.id == GachaRoll.gacha_set_id).where(GachaSet.project_id == pid)
    targets = (await db.execute(select(Target.id, Target.receive_last_opened_at).where(Target.project_id == pid, Target.is_archived == False))).all()  # noqa: E712
    last = dict((await db.execute(select(GachaRoll.target_id, func.max(GachaRoll.rolled_at)).join(Target, Target.id == GachaRoll.target_id)
                                  .where(Target.project_id == pid).group_by(GachaRoll.target_id))).all())

    def _aware(d):
        return d.replace(tzinfo=timezone.utc) if d is not None and d.tzinfo is None else d
    unopened = sum(1 for tid, opened in targets if last.get(tid) is not None and (opened is None or _aware(opened) < _aware(last[tid])))
    files = (await db.execute(select(func.count(File.id), func.coalesce(func.sum(File.file_size), 0),
                                     func.count(File.id).filter(File.stock_quantity == 0)).where(in_library_of(pid)))).one()
    return {
        "sets": {k: int(v) for k, v in sets.items()},
        "listeners": len(targets),
        "unopened": unopened,
        "files": int(files[0]), "file_bytes": int(files[1]), "out_of_stock": int(files[2]),
        "rolls_total": int(await db.scalar(rolls) or 0),
        "rolls_today": int(await db.scalar(rolls.where(GachaRoll.rolled_at >= start)) or 0),
        "pt_total": int(await db.scalar(select(func.coalesce(func.sum(GachaRoll.pt_spent), 0)).join(GachaSet, GachaSet.id == GachaRoll.gacha_set_id).where(GachaSet.project_id == pid)) or 0),
    }
