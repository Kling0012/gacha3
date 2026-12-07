"""履歴から直す（A-1、2026-11-22）。1 回の引きの中身・取り消し・戻す・個数・譲渡・変換・再送信。配信者だけ。"""
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel, Field
from sqlalchemy.ext.asyncio import AsyncSession

from app.database import get_db
from app.models.user import User
from app.routers.auth import get_current_user
from app.services import draw_edit
from app.services.project import is_project_owner

router = APIRouter()


async def _owner(db: AsyncSession, user: User, pid: int) -> None:
    if not await is_project_owner(db, user.id, pid):
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="この操作にはイベントオーナー権限が必要です")


class AdjustBody(BaseModel):
    prize_id: int
    count: int = Field(..., ge=0)


class TransferBody(BaseModel):
    target_id: int
    prize_id: Optional[int] = None
    count: Optional[int] = Field(None, ge=1)


class ConvertBody(BaseModel):
    from_prize_id: int
    to_prize_id: int
    count: int = Field(1, ge=1)


@router.get("/projects/{pid}/draws/{ref}")
async def get_draw(pid: int, ref: str, user: User = Depends(get_current_user), db: AsyncSession = Depends(get_db)):
    await _owner(db, user, pid)
    return await draw_edit.detail(db, pid, ref)


async def _done(db: AsyncSession, pid: int, draw) -> dict:
    await db.commit()
    return await draw_edit.detail(db, pid, f"d{draw.id}")


@router.post("/projects/{pid}/draws/{ref}/void")
async def void_draw(pid: int, ref: str, user: User = Depends(get_current_user), db: AsyncSession = Depends(get_db)):
    await _owner(db, user, pid)
    return await _done(db, pid, await draw_edit.void(db, pid, ref, user.id))


@router.post("/projects/{pid}/draws/{ref}/restore")
async def restore_draw(pid: int, ref: str, user: User = Depends(get_current_user), db: AsyncSession = Depends(get_db)):
    await _owner(db, user, pid)
    return await _done(db, pid, await draw_edit.restore(db, pid, ref, user.id))


@router.post("/projects/{pid}/draws/{ref}/adjust")
async def adjust_draw(pid: int, ref: str, body: AdjustBody, user: User = Depends(get_current_user), db: AsyncSession = Depends(get_db)):
    await _owner(db, user, pid)
    return await _done(db, pid, await draw_edit.adjust(db, pid, ref, user.id, body.prize_id, body.count))


@router.post("/projects/{pid}/draws/{ref}/transfer")
async def transfer_draw(pid: int, ref: str, body: TransferBody, user: User = Depends(get_current_user), db: AsyncSession = Depends(get_db)):
    await _owner(db, user, pid)
    return await _done(db, pid, await draw_edit.transfer(db, pid, ref, user.id, body.target_id, body.prize_id, body.count))


@router.post("/projects/{pid}/draws/{ref}/convert")
async def convert_draw(pid: int, ref: str, body: ConvertBody, user: User = Depends(get_current_user), db: AsyncSession = Depends(get_db)):
    await _owner(db, user, pid)
    return await _done(db, pid, await draw_edit.convert(db, pid, ref, user.id, body.from_prize_id, body.to_prize_id, body.count))


@router.post("/projects/{pid}/draws/{ref}/resend")
async def resend_draw(pid: int, ref: str, user: User = Depends(get_current_user), db: AsyncSession = Depends(get_db)):
    """Discord の送り先へもう一度送る。送り先が無ければ 409。"""
    await _owner(db, user, pid)
    d = await draw_edit.detail(db, pid, ref)
    if not d["can_resend"]:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="このメンバーには Discord の送り先がありません")
    if d["voided"]:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="取り消した記録は送れません")
    from app.models.gacha import GachaSet
    from app.models.project import Project
    from app.models.target import Target
    from app.services import discord, discord_bot
    from app.utils.short_code import share_path
    t = await db.get(Target, d["target_id"])
    template = (await db.get(Project, pid)).discord_message_template
    res = draw_edit.message_for(d)
    listed = None  # 全部
    if (await db.get(GachaSet, d["gacha_set_id"])).discord_new_only:  # 回した時と同じく新しい物だけ（#385）
        new = await draw_edit.new_prize_ids(db, pid, ref)
        listed = [r for r in res["results"] if r["prize_id"] in new]
        if not listed:
            raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="この引きには新しく取った景品が無いので、送る物がありません")
    link = discord.full_url(share_path(t.short_code)) if t and not t.is_archived and t.short_code else None
    draw, _, _ = await draw_edit.resolve(db, pid, ref)
    await draw_edit._log(db, pid, user.id, "resend", draw, {"rolls": d["rolls"]}, target_id=d["target_id"])
    await db.commit()
    await discord_bot.send_if_set(pid, d["target_id"], discord.roll_message(res, link, listed=listed, template=template), discord.roll_message(res, None, listed=listed, template=template))
    return {"ok": True}
