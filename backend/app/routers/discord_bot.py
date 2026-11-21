"""Discord の Bot（#113〜#116）。配信者の特典配布用サーバーに Bot を招待し、リスナーごとに個人チャンネルを結び付ける。"""
from typing import List, Optional

from fastapi import APIRouter, Depends, HTTPException, Response, status
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.database import get_db
from app.models.project import Project
from app.models.target import Target
from app.models.user import User
from app.routers.auth import get_current_user
from app.schemas.target import DiscordForTarget
from app.services import discord_bot as bot
from app.services.project import is_project_owner

router = APIRouter()


async def _project(db: AsyncSession, user: User, pid: int) -> Project:
    if not await is_project_owner(db, user.id, pid):
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="この操作にはプロジェクトオーナー権限が必要です")
    p = await db.get(Project, pid)
    if p is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="プロジェクトが見つかりません")
    return p


def _need_guild(p: Project) -> str:
    if not bot.enabled():
        raise HTTPException(status_code=status.HTTP_503_SERVICE_UNAVAILABLE, detail="Discord の Bot は準備中です")
    if not p.discord_guild_id:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="先に Bot をサーバーに招待してください")
    return p.discord_guild_id


async def _target(db: AsyncSession, pid: int, tid: int) -> Target:
    t = await db.scalar(select(Target).where(Target.id == tid, Target.project_id == pid))
    if t is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="リスナーが見つかりません")
    return t


@router.get("/projects/{pid}/discord")
async def get_discord(pid: int, user: User = Depends(get_current_user), db: AsyncSession = Depends(get_db)):
    """招待の権限は最小（見る・送る・埋め込み・添付）。カテゴリを選んだ（新しく作るを使う）ときだけ管理の権限を足す。"""
    p = await _project(db, user, pid)
    on = bot.enabled()
    return {
        "enabled": on,
        "guild": {"id": p.discord_guild_id, "name": p.discord_guild_name} if p.discord_guild_id else None,
        "invite_url": bot.invite_url(pid, user.id, bool(p.discord_category_ids)) if on else None,
        # リスナーを作るときの 3 択用: 「新しく作る」を出せるか
        "can_create": bool(on and p.discord_guild_id and p.discord_category_ids),
    }


class LinkBody(BaseModel):
    code: str = Field(..., min_length=1, max_length=200)
    state: str = Field(..., min_length=1, max_length=400)


@router.post("/discord/link")
async def link_guild(data: LinkBody, user: User = Depends(get_current_user), db: AsyncSession = Depends(get_db)):
    """招待から戻ってきた code を交換して、Discord が返したサーバーだけを結び付ける。"""
    st = bot.read_state(data.state)
    if not st or st.get("u") != user.id:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="招待の確認が切れました。もう一度招待してください")
    p = await _project(db, user, int(st["p"]))
    if not bot.enabled():
        raise HTTPException(status_code=status.HTTP_503_SERVICE_UNAVAILABLE, detail="Discord の Bot は準備中です")
    g = await bot.exchange_code(data.code)
    if g is None:
        raise HTTPException(status_code=status.HTTP_502_BAD_GATEWAY, detail="Discord でサーバーを確かめられませんでした。もう一度招待してください")
    if p.discord_guild_id and p.discord_guild_id != g["id"]:
        p.discord_category_ids = None
        # 別のサーバーに替えたら、前のサーバーのチャンネルの結び付けは外す
        for t in (await db.scalars(select(Target).where(Target.project_id == p.id))).all():
            t.discord_channel_id = None
            t.discord_last_error = None
    p.discord_guild_id, p.discord_guild_name = g["id"], g["name"]
    await db.commit()
    return {"project_id": p.id, "guild": g}


@router.delete("/projects/{pid}/discord", status_code=status.HTTP_204_NO_CONTENT)
async def unlink_guild(pid: int, user: User = Depends(get_current_user), db: AsyncSession = Depends(get_db)):
    p = await _project(db, user, pid)
    p.discord_guild_id = p.discord_guild_name = None
    p.discord_category_ids = None
    for t in (await db.scalars(select(Target).where(Target.project_id == pid))).all():
        t.discord_channel_id = None
        t.discord_last_error = None
    await db.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.get("/projects/{pid}/discord/channels")
async def channels(pid: int, user: User = Depends(get_current_user), db: AsyncSession = Depends(get_db)):
    """サーバーのテキストチャンネル（カテゴリごと）と、カテゴリの埋まり具合・Bot の足りない権限。"""
    p = await _project(db, user, pid)
    gid = _need_guild(p)
    st, chans, cats = await bot.list_channels(gid)
    if st != 200:
        raise HTTPException(status_code=status.HTTP_502_BAD_GATEWAY, detail=bot.reason(st))
    total = await bot.count_all(gid)
    return {
        "guild": {"id": gid, "name": p.discord_guild_name},
        "missing_permissions": await bot.missing_permissions(gid, for_create=bool(p.discord_category_ids)),
        "channels": chans,
        "categories": [{"id": k, "name": v, "count": sum(1 for c in chans if c["parent_id"] == k)} for k, v in cats.items()],
        "total": total, "limit": bot.PER_GUILD, "per_category": bot.PER_CATEGORY,
        "category_ids": p.discord_category_ids or [],
        "categories_full": bool(p.discord_category_ids) and all(sum(1 for c in chans if c["parent_id"] == x) >= bot.PER_CATEGORY for x in p.discord_category_ids),
    }


class SettingsBody(BaseModel):
    category_ids: List[str] = Field(default_factory=list, max_length=20)  # 上から順に使う


@router.put("/projects/{pid}/discord/settings")
async def save_settings(pid: int, data: SettingsBody, user: User = Depends(get_current_user), db: AsyncSession = Depends(get_db)):
    p = await _project(db, user, pid)
    gid = _need_guild(p)
    ids = list(dict.fromkeys(data.category_ids))
    if ids:
        st, _, cats = await bot.list_channels(gid)
        if st != 200:
            raise HTTPException(status_code=status.HTTP_502_BAD_GATEWAY, detail=bot.reason(st))
        if any(not x.isdigit() or x not in cats for x in ids):
            raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail="このサーバーのカテゴリを選んでください")
    p.discord_category_ids = ids or None
    await db.commit()
    return {"category_ids": ids}


async def channel_for_new_target(db: AsyncSession, pid: int, name: str, opt: DiscordForTarget) -> str:
    """リスナーを作る前に送り先を決める。既存はこのサーバーのテキストチャンネルか確かめ、新しくは選んだカテゴリに作る（#116）。"""
    p = await db.get(Project, pid)
    if p is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="プロジェクトが見つかりません")
    gid = _need_guild(p)
    if opt.channel_id:
        st, chans, _ = await bot.list_channels(gid)
        if st != 200:
            raise HTTPException(status_code=status.HTTP_502_BAD_GATEWAY, detail=bot.reason(st))
        if opt.channel_id not in {c["id"] for c in chans}:
            raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail="このサーバーのテキストチャンネルを選んでください")
        return opt.channel_id
    if not p.discord_category_ids:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Discord の設定で、チャンネルを作るカテゴリを選んでください")
    try:
        ch = await bot.create_personal_channel(gid, p.discord_category_ids, name)
    except bot.CreateError as e:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=e.message)
    return ch["id"]


class TargetDiscordBody(BaseModel):
    """既存のリスナーの送り先（TargetsTab の行、#114）。null = 外す（チャンネル自体は消さない）。"""
    discord: Optional[DiscordForTarget] = None


@router.put("/projects/{pid}/targets/{tid}/discord-channel")
async def set_target_discord(pid: int, tid: int, data: TargetDiscordBody, user: User = Depends(get_current_user), db: AsyncSession = Depends(get_db)):
    """結び付け・付け替え・外す。作るときと同じ 3 択（付けない／既存から選ぶ／新しく作る）。"""
    p = await _project(db, user, pid)
    t = await _target(db, pid, tid)
    if t.is_archived:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="アーカイブ済みのリスナーです")
    if data.discord is None:
        t.discord_channel_id = None
    else:
        _need_guild(p)
        t.discord_channel_id = await channel_for_new_target(db, pid, t.name, data.discord)
    t.discord_last_error = None
    await db.commit()
    return {"id": t.id, "discord_channel_id": t.discord_channel_id}
