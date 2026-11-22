"""Discord の Bot（#113〜#116）。配信者の特典配布用サーバーに Bot を招待し、リスナーごとに個人チャンネルを結び付ける。

D3（2026-11-21）: サーバーとカテゴリは配信者（users）に 1 つ、送り先は人（listeners）。
口は配信者の /discord…（2026-11-22）。今までの /projects/{pid}/discord… は古い読み手のために残し、
そのプロジェクトのオーナーの値を同じ中身で返す。
"""
from typing import List, Optional

from fastapi import APIRouter, Depends, HTTPException, Response, status
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.database import get_db
from app.models.listener import Listener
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


async def _owner(db: AsyncSession, p: Project) -> User:
    return await db.get(User, p.created_by)


def _need_guild(u: User) -> str:
    if not bot.enabled():
        raise HTTPException(status_code=status.HTTP_503_SERVICE_UNAVAILABLE, detail="Discord の Bot は準備中です")
    if not u.discord_guild_id:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="先に Bot をサーバーに招待してください")
    return u.discord_guild_id


async def _clear_channels(db: AsyncSession, owner_id: int) -> None:
    """サーバーを替えた・外したら、その配信者の人の送り先を外す（チャンネル自体は消さない）。"""
    for lis in (await db.scalars(select(Listener).where(Listener.owner_id == owner_id))).all():
        lis.discord_channel_id = None
        lis.discord_last_error = None


async def _target(db: AsyncSession, pid: int, tid: int) -> Target:
    t = await db.scalar(select(Target).where(Target.id == tid, Target.project_id == pid))
    if t is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="リスナーが見つかりません")
    return t


# ---- 中身（配信者 u の値）。新しい口も古い口もここを通る

def _state_out(u: User, project_id: Optional[int]) -> dict:
    """招待の権限は最小（見る・送る・埋め込み・添付）。カテゴリを選んだ（新しく作るを使う）ときだけ管理の権限を足す。"""
    on = bot.enabled()
    return {
        "enabled": on,
        "guild": {"id": u.discord_guild_id, "name": u.discord_guild_name} if u.discord_guild_id else None,
        "invite_url": bot.invite_url(project_id, u.id, bool(u.discord_category_ids)) if on else None,
        # リスナーを作るときの 3 択用: 「新しく作る」を出せるか
        "can_create": bool(on and u.discord_guild_id and u.discord_category_ids),
    }


async def _unlink(db: AsyncSession, u: User) -> Response:
    u.discord_guild_id = u.discord_guild_name = None
    u.discord_category_ids = None
    await _clear_channels(db, u.id)
    await db.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)


async def _channels(u: User) -> dict:
    """サーバーのテキストチャンネル（カテゴリごと）と、カテゴリの埋まり具合・Bot の足りない権限。"""
    gid = _need_guild(u)
    st, chans, cats = await bot.list_channels(gid)
    if st != 200:
        raise HTTPException(status_code=status.HTTP_502_BAD_GATEWAY, detail=bot.reason(st))
    total = await bot.count_all(gid)
    return {
        "guild": {"id": gid, "name": u.discord_guild_name},
        "missing_permissions": await bot.missing_permissions(gid, for_create=bool(u.discord_category_ids)),
        "channels": chans,
        "categories": [{"id": k, "name": v, "count": sum(1 for c in chans if c["parent_id"] == k)} for k, v in cats.items()],
        "total": total, "limit": bot.PER_GUILD, "per_category": bot.PER_CATEGORY,
        "category_ids": u.discord_category_ids or [],
        "categories_full": bool(u.discord_category_ids) and all(sum(1 for c in chans if c["parent_id"] == x) >= bot.PER_CATEGORY for x in u.discord_category_ids),
    }


class SettingsBody(BaseModel):
    category_ids: List[str] = Field(default_factory=list, max_length=20)  # 上から順に使う


async def _save_settings(db: AsyncSession, u: User, data: SettingsBody) -> dict:
    gid = _need_guild(u)
    ids = list(dict.fromkeys(data.category_ids))
    if ids:
        st, _, cats = await bot.list_channels(gid)
        if st != 200:
            raise HTTPException(status_code=status.HTTP_502_BAD_GATEWAY, detail=bot.reason(st))
        if any(not x.isdigit() or x not in cats for x in ids):
            raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail="このサーバーのカテゴリを選んでください")
    u.discord_category_ids = ids or None
    await db.commit()
    return {"category_ids": ids}


async def channel_for(u: User, name: str, opt: DiscordForTarget) -> str:
    """人の送り先を決める。既存はこのサーバーのテキストチャンネルか確かめ、新しくは選んだカテゴリに作る（#116）。"""
    gid = _need_guild(u)
    if opt.channel_id:
        st, chans, _ = await bot.list_channels(gid)
        if st != 200:
            raise HTTPException(status_code=status.HTTP_502_BAD_GATEWAY, detail=bot.reason(st))
        if opt.channel_id not in {c["id"] for c in chans}:
            raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail="このサーバーのテキストチャンネルを選んでください")
        return opt.channel_id
    if not u.discord_category_ids:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Discord の設定で、チャンネルを作るカテゴリを選んでください")
    try:
        ch = await bot.create_personal_channel(gid, u.discord_category_ids, name)
    except bot.CreateError as e:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=e.message)
    return ch["id"]


class TargetDiscordBody(BaseModel):
    """既存の人の送り先。null = 外す（チャンネル自体は消さない）。"""
    discord: Optional[DiscordForTarget] = None


async def _set_listener_channel(db: AsyncSession, u: User, lis: Listener, data: TargetDiscordBody) -> None:
    if data.discord is None:
        lis.discord_channel_id = None
    else:
        lis.discord_channel_id = await channel_for(u, lis.name, data.discord)
    lis.discord_last_error = None
    await db.commit()


# ---- 配信者の口（2026-11-22）

@router.get("/discord")
async def get_discord_mine(user: User = Depends(get_current_user)):
    return _state_out(user, None)


@router.delete("/discord", status_code=status.HTTP_204_NO_CONTENT)
async def unlink_guild_mine(user: User = Depends(get_current_user), db: AsyncSession = Depends(get_db)):
    return await _unlink(db, user)


@router.get("/discord/channels")
async def channels_mine(user: User = Depends(get_current_user)):
    return await _channels(user)


@router.put("/discord/settings")
async def save_settings_mine(data: SettingsBody, user: User = Depends(get_current_user), db: AsyncSession = Depends(get_db)):
    return await _save_settings(db, user, data)


@router.put("/listeners/{lid}/discord-channel")
async def set_listener_discord(lid: int, data: TargetDiscordBody, user: User = Depends(get_current_user), db: AsyncSession = Depends(get_db)):
    """人の詳細から送り先を付け替える・外す。作るときと同じ 3 択（付けない／既存から選ぶ／新しく作る）。"""
    lis = await db.get(Listener, lid)
    if lis is None or lis.owner_id != user.id:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="リスナーが見つかりません")
    if lis.is_archived:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="アーカイブ済みのリスナーです")
    await _set_listener_channel(db, user, lis, data)
    return {"id": lis.id, "discord_channel_id": lis.discord_channel_id}


class LinkBody(BaseModel):
    code: str = Field(..., min_length=1, max_length=200)
    state: str = Field(..., min_length=1, max_length=400)


@router.post("/discord/link")
async def link_guild(data: LinkBody, user: User = Depends(get_current_user), db: AsyncSession = Depends(get_db)):
    """招待から戻ってきた code を交換して、Discord が返したサーバーだけを結び付ける。
    state に p があるのは古いプロジェクトの画面から出した招待（そのプロジェクトのオーナーに付ける・project_id を返す）。"""
    st = bot.read_state(data.state)
    if not st or st.get("u") != user.id:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="招待の確認が切れました。もう一度招待してください")
    p = await _project(db, user, int(st["p"])) if st.get("p") else None
    u = await _owner(db, p) if p else user
    if not bot.enabled():
        raise HTTPException(status_code=status.HTTP_503_SERVICE_UNAVAILABLE, detail="Discord の Bot は準備中です")
    g = await bot.exchange_code(data.code)
    if g is None:
        raise HTTPException(status_code=status.HTTP_502_BAD_GATEWAY, detail="Discord でサーバーを確かめられませんでした。もう一度招待してください")
    if u.discord_guild_id and u.discord_guild_id != g["id"]:
        u.discord_category_ids = None
        # 別のサーバーに替えたら、前のサーバーのチャンネルの結び付けは外す
        await _clear_channels(db, u.id)
    u.discord_guild_id, u.discord_guild_name = g["id"], g["name"]
    await db.commit()
    return {"project_id": p.id if p else None, "guild": g}


# ---- 古い口（/projects/{pid}/…）。そのプロジェクトのオーナーの値を同じ中身で返す

@router.get("/projects/{pid}/discord")
async def get_discord(pid: int, user: User = Depends(get_current_user), db: AsyncSession = Depends(get_db)):
    return _state_out(await _owner(db, await _project(db, user, pid)), pid)


@router.delete("/projects/{pid}/discord", status_code=status.HTTP_204_NO_CONTENT)
async def unlink_guild(pid: int, user: User = Depends(get_current_user), db: AsyncSession = Depends(get_db)):
    return await _unlink(db, await _owner(db, await _project(db, user, pid)))


@router.get("/projects/{pid}/discord/channels")
async def channels(pid: int, user: User = Depends(get_current_user), db: AsyncSession = Depends(get_db)):
    return await _channels(await _owner(db, await _project(db, user, pid)))


@router.put("/projects/{pid}/discord/settings")
async def save_settings(pid: int, data: SettingsBody, user: User = Depends(get_current_user), db: AsyncSession = Depends(get_db)):
    return await _save_settings(db, await _owner(db, await _project(db, user, pid)), data)


async def channel_for_new_target(db: AsyncSession, pid: int, name: str, opt: DiscordForTarget) -> str:
    """リスナーを作る前に送り先を決める（targets の作成から）。"""
    p = await db.get(Project, pid)
    if p is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="プロジェクトが見つかりません")
    return await channel_for(await _owner(db, p), name, opt)


@router.put("/projects/{pid}/targets/{tid}/discord-channel")
async def set_target_discord(pid: int, tid: int, data: TargetDiscordBody, user: User = Depends(get_current_user), db: AsyncSession = Depends(get_db)):
    """参加者の行から。送り先は人に付く（D3）: どのプロジェクトから変えても同じ人の送り先。"""
    u = await _owner(db, await _project(db, user, pid))
    t = await _target(db, pid, tid)
    if t.is_archived:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="アーカイブ済みのリスナーです")
    lis = await db.get(Listener, t.listener_id) if t.listener_id else None
    if lis is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="リスナーが見つかりません")
    await _set_listener_channel(db, u, lis, data)
    return {"id": t.id, "discord_channel_id": lis.discord_channel_id}
