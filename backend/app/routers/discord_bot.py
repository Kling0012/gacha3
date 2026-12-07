"""Discord の Bot（#113〜#116）。配信者の特典配布用サーバーに Bot を招待し、メンバーごとに個人チャンネルを結び付ける。

サーバーは配信者ごとに複数（discord_guilds、2026-11-22 利用者「複数」）。カテゴリはサーバーごと、送り先はメンバー × サーバーで 1 つ
（listener_discord_channels、2026-11-23 案 A）。結果を送るサーバーはイベントごとに選ぶ（projects.discord_send_guild_id）。口は配信者の /discord…。guild_id を付けない古い口・古い画面は最初のサーバーを使う。
今までの /projects/{pid}/discord… は古い読み手のために残し、そのイベントのオーナーの値を同じ中身で返す。
"""
import asyncio
from typing import List, Optional

from fastapi import APIRouter, Depends, HTTPException, Query, Response, status
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.database import get_db
from app.models.discord_guild import DiscordGuild
from app.models.listener import Listener
from app.models.project import Project
from app.models.target import Target
from app.models.user import User
from app.routers.auth import get_current_user
from app.schemas.target import DiscordForTarget
from app.services import discord_bot as bot
from app.services import discord_guilds as guilds
from app.services.project import is_project_owner

router = APIRouter()


async def _project(db: AsyncSession, user: User, pid: int) -> Project:
    if not await is_project_owner(db, user.id, pid):
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="この操作にはイベントオーナー権限が必要です")
    p = await db.get(Project, pid)
    if p is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="イベントが見つかりません")
    return p


async def _owner(db: AsyncSession, p: Project) -> User:
    return await db.get(User, p.created_by)


async def _need_guild(db: AsyncSession, u: User, guild_id: Optional[str] = None) -> DiscordGuild:
    if not bot.enabled():
        raise HTTPException(status_code=status.HTTP_503_SERVICE_UNAVAILABLE, detail="Discord の Bot は準備中です")
    g = await guilds.find(db, u, guild_id)
    if g is None:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT,
                            detail="先に Bot をサーバーに招待してください" if guild_id is None else "このサーバーはつないでいません")
    return g


async def _target(db: AsyncSession, pid: int, tid: int) -> Target:
    t = await db.scalar(select(Target).where(Target.id == tid, Target.project_id == pid))
    if t is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="メンバーが見つかりません")
    return t


# ---- 中身（配信者 u の値）。新しい口も古い口もここを通る

async def _state_out(db: AsyncSession, u: User, project_id: Optional[int]) -> dict:
    """招待はチャンネルを作る権限も最初から求める。
    guild・can_create は前の画面のため（最初のサーバー）。"""
    on = bot.enabled()
    gs = await guilds.guilds_of(db, u) if on or u.discord_guild_id else []
    slot = await guilds.slot_state(db, u)
    await db.commit()
    out_gs = [{"id": g.guild_id, "name": g.name, "category_ids": g.category_ids or [], "visible_category_ids": g.visible_category_ids,
               "can_create": bool(on and g.category_ids), "enabled": g.enabled is not False, "active": g.guild_id in slot["active"]} for g in gs]
    gw = None
    if on:
        from app.discord_gateway import read_status
        st = await read_status()
        gw = {"online": bool(st and st.get("state") == "online"), "user": (st or {}).get("user")}
    return {
        "enabled": on,
        "guilds": out_gs,
        "guild": {"id": out_gs[0]["id"], "name": out_gs[0]["name"]} if out_gs else None,
        "invite_url": bot.invite_url(project_id, u.id) if on else None,
        "can_create": bool(out_gs and out_gs[0]["can_create"]),
        "bot": gw,
        "send_link": u.discord_send_link is not False,
        "slots": slot["slots"],
        "reselect": slot["reselect"],
    }


async def _unlink_all(db: AsyncSession, u: User) -> Response:
    gs = await guilds.guilds_of(db, u)
    for g in gs:
        await guilds.remove(db, u, g, only_one=True)
    await db.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)


async def _channels(db: AsyncSession, u: User, guild_id: Optional[str]) -> dict:
    """サーバーのテキストチャンネル（カテゴリごと）と、カテゴリの埋まり具合・Bot の足りない権限。"""
    g = await _need_guild(db, u, guild_id)
    await db.commit()
    st, chans, cats = await bot.list_channels(g.guild_id)
    if st != 200:
        raise HTTPException(status_code=status.HTTP_502_BAD_GATEWAY, detail=bot.reason(st))
    total = await bot.count_all(g.guild_id)
    ids = g.category_ids or []
    return {
        "guild": {"id": g.guild_id, "name": g.name},
        "missing_permissions": await bot.missing_permissions(g.guild_id, for_create=True),
        "channels": chans,
        "categories": [{"id": k, "name": v, "count": sum(1 for c in chans if c["parent_id"] == k)} for k, v in cats.items()],
        "total": total, "limit": bot.PER_GUILD, "per_category": bot.PER_CATEGORY,
        "category_ids": ids,
        "visible_category_ids": g.visible_category_ids,
        "categories_full": bool(ids) and all(sum(1 for c in chans if c["parent_id"] == x) >= bot.PER_CATEGORY for x in ids),
    }


class SettingsBody(BaseModel):
    category_ids: List[str] = Field(default_factory=list, max_length=20)  # 上から順に使う
    guild_id: Optional[str] = Field(None, max_length=32, pattern=r"^\d+$")
    # 表示するカテゴリ。送らなければ変えない、null = 全部。"none" はカテゴリなし
    visible_category_ids: Optional[List[str]] = Field(None, max_length=60)


async def _save_settings(db: AsyncSession, u: User, data: SettingsBody) -> dict:
    g = await _need_guild(db, u, data.guild_id)
    ids = list(dict.fromkeys(data.category_ids))
    vis_set = "visible_category_ids" in data.model_fields_set
    vis = list(dict.fromkeys(data.visible_category_ids)) if vis_set and data.visible_category_ids is not None else None
    if vis_set and vis is not None and not vis:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail="表示するカテゴリを 1 つ以上選んでください")
    if ids or vis:
        st, _, cats = await bot.list_channels(g.guild_id)
        if st != 200:
            raise HTTPException(status_code=status.HTTP_502_BAD_GATEWAY, detail=bot.reason(st))
        if any(not x.isdigit() or x not in cats for x in ids) or any(x != "none" and (not x.isdigit() or x not in cats) for x in vis or []):
            raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail="このサーバーのカテゴリを選んでください")
    g.category_ids = ids or None
    if vis_set:
        g.visible_category_ids = vis
    if u.discord_guild_id == g.guild_id:  # 前の形の列も合わせておく（前の版に戻したとき同じ値）
        u.discord_category_ids = g.category_ids
    await db.commit()
    return {"category_ids": ids, "visible_category_ids": g.visible_category_ids}


async def channel_for(db: AsyncSession, u: User, name: str, opt: DiscordForTarget) -> tuple[str, str]:
    """人の送り先を決める: (チャンネル, サーバー)。既存はそのサーバーのテキストチャンネルか確かめ、新しくは選んだカテゴリに作る（#116）。"""
    g = await _need_guild(db, u, opt.guild_id)
    if opt.channel_id:
        st, chans, _ = await bot.list_channels(g.guild_id)
        if st != 200:
            raise HTTPException(status_code=status.HTTP_502_BAD_GATEWAY, detail=bot.reason(st))
        if opt.channel_id not in {c["id"] for c in chans}:
            raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail="このサーバーのテキストチャンネルを選んでください")
        return opt.channel_id, g.guild_id
    if not g.category_ids:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Discord のページで、チャンネルを作るカテゴリを選んでください")
    try:
        ch = await bot.create_personal_channel(g.guild_id, g.category_ids, name)
    except bot.CreateError as e:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=e.message)
    return ch["id"], g.guild_id


class TargetDiscordBody(BaseModel):
    """既存のメンバーの送り先。null = 外す（チャンネル自体は消さない）。"""
    discord: Optional[DiscordForTarget] = None


async def _set_listener_channel(db: AsyncSession, u: User, lis: Listener, data: TargetDiscordBody, guild_id: Optional[str]) -> Optional[str]:
    """guild_id のサーバーでの送り先を置き換える（data.discord.guild_id があればそちら）。外すときに guild_id が無ければ全部外す。
    返すのは新しいチャンネル。"""
    if data.discord is None:
        if guild_id is None:
            for c in (await guilds.channels_of(db, [lis.id])).get(lis.id, {}).values():
                await db.delete(c)
        else:
            await guilds.set_channel(db, lis.id, guild_id, None)
        await db.commit()
        return None
    opt = data.discord if data.discord.guild_id or not guild_id else data.discord.model_copy(update={"guild_id": guild_id})
    cid, gid = await channel_for(db, u, lis.name, opt)
    await guilds.set_channel(db, lis.id, gid, cid)
    await db.commit()
    return cid


async def _first_guild(db: AsyncSession, u: User) -> Optional[str]:
    g = await guilds.find(db, u, None)
    return g.guild_id if g else None


# ---- 配信者の口（2026-11-22）

@router.get("/discord")
async def get_discord_mine(user: User = Depends(get_current_user), db: AsyncSession = Depends(get_db)):
    return await _state_out(db, user, None)


@router.delete("/discord", status_code=status.HTTP_204_NO_CONTENT)
async def unlink_all_mine(user: User = Depends(get_current_user), db: AsyncSession = Depends(get_db)):
    return await _unlink_all(db, user)


@router.delete("/discord/guilds/{guild_id}", status_code=status.HTTP_204_NO_CONTENT)
async def unlink_guild_mine(guild_id: str, user: User = Depends(get_current_user), db: AsyncSession = Depends(get_db)):
    gs = await guilds.guilds_of(db, user)
    g = next((x for x in gs if x.guild_id == guild_id), None)
    if g is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="このサーバーはつないでいません")
    await guilds.remove(db, user, g, only_one=len(gs) == 1)
    await db.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.get("/discord/channels")
async def channels_mine(guild_id: Optional[str] = Query(None, max_length=32), user: User = Depends(get_current_user), db: AsyncSession = Depends(get_db)):
    return await _channels(db, user, guild_id)


@router.put("/discord/settings")
async def save_settings_mine(data: SettingsBody, user: User = Depends(get_current_user), db: AsyncSession = Depends(get_db)):
    return await _save_settings(db, user, data)


class PrefsBody(BaseModel):
    send_link: bool


@router.put("/discord/preferences")
async def save_prefs(data: PrefsBody, user: User = Depends(get_current_user), db: AsyncSession = Depends(get_db)):
    """送る中身（受け取りリンクを付けるか）。配信者ごと。"""
    user.discord_send_link = data.send_link
    await db.commit()
    return {"send_link": data.send_link}


@router.get("/discord/members")
async def members(guild_id: Optional[str] = Query(None, max_length=32), user: User = Depends(get_current_user), db: AsyncSession = Depends(get_db)):
    """メンバーごとの、そのサーバー（無ければ最初のサーバー）での送り先と、最後に送れた時刻・失敗の理由。
    チャンネルの名前は Discord に 1 回だけ聞く。読めなければ名前は空。"""
    g = await guilds.find(db, user, guild_id)
    await db.commit()
    people = (await db.scalars(select(Listener).where(Listener.owner_id == user.id, Listener.is_archived.is_(False)).order_by(Listener.name_key))).all()
    if g is None:
        return {"guild_id": None, "items": [{"id": p.id, "name": p.name, "channel_id": None, "channel_name": None, "guild_id": None, "guild_name": None,
                                              "last_sent_at": None, "last_error": None} for p in people]}
    rows = await guilds.channels_of(db, [p.id for p in people])
    names: dict[str, str] = {}
    if bot.enabled():
        st, chans, _ = await bot.list_channels(g.guild_id)
        if st == 200:
            names = {c["id"]: c["name"] for c in chans}
    items = []
    for p in people:
        c = rows.get(p.id, {}).get(g.guild_id)
        items.append({
            "id": p.id, "name": p.name,
            "channel_id": c.channel_id if c else None, "channel_name": names.get(c.channel_id) if c else None,
            "guild_id": g.guild_id if c else None, "guild_name": g.name if c else None,
            "last_sent_at": c.last_sent_at if c else None, "last_error": c.last_error if c else None,
        })
    return {"guild_id": g.guild_id, "items": items}


@router.get("/discord/guild-members")
async def guild_members(user: User = Depends(get_current_user), db: AsyncSession = Depends(get_db)):
    """回す画面の名前の候補（A-2）: つないだサーバーのメンバーの名前。選んでも名前が入るだけで結び付けない。
    読めなければ names は空、error に 1 行の理由（Server Members Intent が無いときは 403）。"""
    gs = await guilds.guilds_of(db, user)
    await db.commit()
    if not bot.enabled() or not gs:
        return {"names": [], "error": None}
    res = await asyncio.gather(*(bot.list_member_names(g.guild_id) for g in gs))
    names = list(dict.fromkeys(n for st, ns in res if st == 200 for n in ns))
    bad = next((st for st, _ in res if st != 200), None)
    error = None if bad is None else bot.MEMBERS_INTENT_MESSAGE if bad == 403 else bot.reason(bad)
    return {"names": names, "error": error}


async def _mine(db: AsyncSession, user: User, lid: int) -> Listener:
    lis = await db.get(Listener, lid)
    if lis is None or lis.owner_id != user.id:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="メンバーが見つかりません")
    if lis.is_archived:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="アーカイブ済みのメンバーです")
    return lis


@router.put("/discord/members/{lid}")
async def set_member_channel(lid: int, data: TargetDiscordBody, guild_id: Optional[str] = Query(None, max_length=32),
                             user: User = Depends(get_current_user), db: AsyncSession = Depends(get_db)):
    """送り先の付け替え・外す（Discord のページの一覧から）。サーバーは guild_id（無ければ最初のサーバー）。"""
    lis = await _mine(db, user, lid)
    gid = guild_id or (data.discord.guild_id if data.discord else None) or await _first_guild(db, user)
    cid = await _set_listener_channel(db, user, lis, data, gid)
    return {"id": lis.id, "channel_id": cid, "guild_id": gid if cid else None}


@router.post("/discord/members/{lid}/test")
async def test_member(lid: int, guild_id: Optional[str] = Query(None, max_length=32), user: User = Depends(get_current_user), db: AsyncSession = Depends(get_db)):
    """押した人が選んだメンバーの、そのサーバー（無ければ最初のサーバー）のチャンネルに、テストの 1 通を送る。"""
    lis = await _mine(db, user, lid)
    if not bot.enabled():
        raise HTTPException(status_code=status.HTTP_503_SERVICE_UNAVAILABLE, detail="Discord の Bot は準備中です")
    c = await guilds.channel_of(db, lis.id, guild_id or await _first_guild(db, user))
    if c is None:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="送り先がありません")
    st = await bot.post_message(c.channel_id, {
        "content": f"{lis.name} さんへ: ガチャボックスからのテストです。ガチャの結果はここに届きます",
        "allowed_mentions": {"parse": []},
    })
    from datetime import datetime, timezone
    ok = 200 <= st < 300
    if ok:
        c.last_sent_at = datetime.now(timezone.utc)
        c.last_error = None
    else:
        c.last_error = bot.reason(st)
    await db.commit()
    return {"ok": ok, "error": None if ok else c.last_error}


@router.get("/discord/projects")
async def projects_mine(user: User = Depends(get_current_user), db: AsyncSession = Depends(get_db)):
    """イベントごとの、結果を送るサーバー（null = 送らない）。終えたイベントは出さない。"""
    gs = {g.guild_id for g in await guilds.guilds_of(db, user)}
    await db.commit()
    ps = (await db.scalars(select(Project).where(Project.created_by == user.id, Project.status != "archived", Project.is_solo == False).order_by(Project.id.desc()))).all()
    return {"items": [{"id": p.id, "name": p.name, "guild_id": p.discord_send_guild_id if p.discord_send_guild_id in gs else None} for p in ps]}


class SendGuildBody(BaseModel):
    guild_id: Optional[str] = Field(None, max_length=32, pattern=r"^\d+$")


@router.get("/projects/{pid}/discord/guild")
async def get_send_guild(pid: int, user: User = Depends(get_current_user), db: AsyncSession = Depends(get_db)):
    p = await _project(db, user, pid)
    gid = await guilds.send_guild(db, p, await _owner(db, p))
    await db.commit()
    return {"guild_id": gid}


@router.put("/projects/{pid}/discord/guild")
async def save_send_guild(pid: int, data: SendGuildBody, user: User = Depends(get_current_user), db: AsyncSession = Depends(get_db)):
    """このイベントで引いた結果を、どのサーバーの個人チャンネルに送るか。null = 送らない。"""
    p = await _project(db, user, pid)
    if data.guild_id is not None:
        owner = await _owner(db, p)
        await _need_guild(db, owner, data.guild_id)
        if data.guild_id not in await guilds.active_ids(db, owner):
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="有効化されていないサーバーには送信できません")
    p.discord_send_guild_id = data.guild_id
    await db.commit()
    return {"guild_id": p.discord_send_guild_id}


class LinkBody(BaseModel):
    code: str = Field(..., min_length=1, max_length=200)
    state: str = Field(..., min_length=1, max_length=400)


@router.post("/discord/link")
async def link_guild(data: LinkBody, user: User = Depends(get_current_user), db: AsyncSession = Depends(get_db)):
    """招待から戻ってきた code を交換して、Discord が返したサーバーを足す（前につないだサーバーはそのまま）。
    同じサーバーを招待し直したら名前だけ新しくする。
    state に p があるのは古いイベントの画面から出した招待（そのイベントのオーナーに付ける・project_id を返す）。"""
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
    row = await guilds.find(db, u, g["id"])
    if row is None:
        # 新しいサーバーは枠に空きがあれば有効、無ければ無効で入る（連携は何個でもできる）
        slot = await guilds.slot_state(db, u)
        room = slot["slots"] is None or (not slot["reselect"] and len(slot["active"]) < slot["slots"])
        db.add(DiscordGuild(owner_id=u.id, guild_id=g["id"], name=g["name"], enabled=room))
    else:
        row.name = g["name"]
    if u.discord_guild_id == g["id"]:
        u.discord_guild_name = g["name"]
    await db.commit()
    return {"project_id": p.id if p else None, "guild": g}


class GuildEnabledBody(BaseModel):
    enabled: bool


@router.put("/discord/guilds/{guild_id}")
async def set_guild_enabled(guild_id: str, data: GuildEnabledBody, user: User = Depends(get_current_user), db: AsyncSession = Depends(get_db)):
    """送る対象にするか（有効化）。有効にできる数を超えるなら 402。枠を超えている間（選び直し中）に 1 つ有効にすると、
    ほかは全部いったん無効にしてから選び直す（利用者 14:36「一度全部外して選び直させる」）。"""
    g = await _need_guild(db, user, guild_id)
    slot = await guilds.slot_state(db, user)
    if data.enabled and slot["slots"] is not None:
        gs = await guilds.guilds_of(db, user)
        if slot["reselect"]:
            for x in gs:
                x.enabled = False
        on = [x for x in gs if x.enabled is not False and x.guild_id != guild_id]
        if len(on) >= slot["slots"]:
            await db.rollback()
            raise HTTPException(status_code=status.HTTP_402_PAYMENT_REQUIRED,
                                detail=f"有効化できるサーバーは {slot['slots']} 件までです。ほかのサーバーを無効化するか、プランを変更してください")
    g.enabled = data.enabled
    await db.commit()
    return await _state_out(db, user, None)


# ---- 古い口（/projects/{pid}/…）。そのイベントのオーナーの最初のサーバーの値を同じ中身で返す

@router.get("/projects/{pid}/discord")
async def get_discord(pid: int, user: User = Depends(get_current_user), db: AsyncSession = Depends(get_db)):
    return await _state_out(db, await _owner(db, await _project(db, user, pid)), pid)


@router.delete("/projects/{pid}/discord", status_code=status.HTTP_204_NO_CONTENT)
async def unlink_guild(pid: int, user: User = Depends(get_current_user), db: AsyncSession = Depends(get_db)):
    return await _unlink_all(db, await _owner(db, await _project(db, user, pid)))


@router.get("/projects/{pid}/discord/channels")
async def channels(pid: int, user: User = Depends(get_current_user), db: AsyncSession = Depends(get_db)):
    return await _channels(db, await _owner(db, await _project(db, user, pid)), None)


@router.put("/projects/{pid}/discord/settings")
async def save_settings(pid: int, data: SettingsBody, user: User = Depends(get_current_user), db: AsyncSession = Depends(get_db)):
    return await _save_settings(db, await _owner(db, await _project(db, user, pid)), data)


class FeedBody(BaseModel):
    """結果を流すチャンネル。channel_id が null = 流さない。"""
    channel_id: Optional[str] = Field(None, max_length=32, pattern=r"^\d+$")
    guild_id: Optional[str] = Field(None, max_length=32, pattern=r"^\d+$")


def _feed_out(p: Project) -> dict:
    return {"channel_id": p.discord_feed_channel_id, "guild_id": p.discord_feed_guild_id, "last_error": p.discord_feed_last_error}


@router.get("/projects/{pid}/discord/feed")
async def get_feed(pid: int, user: User = Depends(get_current_user), db: AsyncSession = Depends(get_db)):
    return _feed_out(await _project(db, user, pid))


@router.put("/projects/{pid}/discord/feed")
async def save_feed(pid: int, data: FeedBody, user: User = Depends(get_current_user), db: AsyncSession = Depends(get_db)):
    """イベントの結果を流すチャンネル（A-2）。選んだサーバーのテキストチャンネルか確かめる。"""
    p = await _project(db, user, pid)
    if data.channel_id is None:
        p.discord_feed_channel_id = p.discord_feed_guild_id = None
    else:
        g = await _need_guild(db, await _owner(db, p), data.guild_id)
        st, chans, _ = await bot.list_channels(g.guild_id)
        if st != 200:
            raise HTTPException(status_code=status.HTTP_502_BAD_GATEWAY, detail=bot.reason(st))
        if data.channel_id not in {c["id"] for c in chans}:
            raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail="このサーバーのテキストチャンネルを選んでください")
        p.discord_feed_channel_id, p.discord_feed_guild_id = data.channel_id, g.guild_id
    p.discord_feed_last_error = None
    await db.commit()
    return _feed_out(p)


class MessageBody(BaseModel):
    """結果の本文の 1 行目（#384）。null・空白だけ = 既定の文面。"""
    template: Optional[str] = Field(..., max_length=1000)


@router.get("/projects/{pid}/discord/message")
async def get_message(pid: int, user: User = Depends(get_current_user), db: AsyncSession = Depends(get_db)):
    return {"template": (await _project(db, user, pid)).discord_message_template}


@router.put("/projects/{pid}/discord/message")
async def save_message(pid: int, data: MessageBody, user: User = Depends(get_current_user), db: AsyncSession = Depends(get_db)):
    p = await _project(db, user, pid)
    p.discord_message_template = data.template if data.template and data.template.strip() else None
    await db.commit()
    return {"template": p.discord_message_template}


async def channel_for_new_target(db: AsyncSession, pid: int, name: str, opt: DiscordForTarget) -> tuple[str, str]:
    """メンバーを作る前に送り先を決める（targets の作成から）。サーバーの指定が無ければ、このイベントが送るサーバー。"""
    p = await db.get(Project, pid)
    if p is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="イベントが見つかりません")
    u = await _owner(db, p)
    if not opt.guild_id:
        gid = await guilds.send_guild(db, p, u)
        if gid:
            opt = opt.model_copy(update={"guild_id": gid})
    return await channel_for(db, u, name, opt)


@router.put("/projects/{pid}/targets/{tid}/discord-channel")
async def set_target_discord(pid: int, tid: int, data: TargetDiscordBody, user: User = Depends(get_current_user), db: AsyncSession = Depends(get_db)):
    """参加者の行から。送り先は人に付く（D3）: どのイベントから変えても同じ人の送り先。"""
    u = await _owner(db, await _project(db, user, pid))
    t = await _target(db, pid, tid)
    if t.is_archived:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="アーカイブ済みのメンバーです")
    lis = await db.get(Listener, t.listener_id) if t.listener_id else None
    if lis is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="メンバーが見つかりません")
    p = await db.get(Project, pid)
    gid = await guilds.send_guild(db, p, u) or await _first_guild(db, u)
    await _set_listener_channel(db, u, lis, data, (data.discord.guild_id if data.discord else None) or gid)
    c = await guilds.channel_of(db, lis.id, gid)  # 返すのはこのイベントが送るサーバーでの送り先
    return {"id": t.id, "discord_channel_id": c.channel_id if c else None}
