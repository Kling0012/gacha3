"""配信者全体のリスナー（人、D1・D2）。利用者 2026-11-21 20:03 の設計案どおり。

- 一覧・詳細（参加したプロジェクト・pt は全部とプロジェクトごと）・名前を変える・アーカイブ／戻す。
- まとめる: 配信者が選んだときだけ（名前で勝手にまとめない）。参加の記録とリンクはそのまま。
- 人ごとの受け取りリンク（D2）: /dl/all/{token}。有効な参加のリンクをまとめて見せる（各プロジェクトのリンクは変えない）。
"""
from datetime import datetime, timezone
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel, Field
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.database import get_db
from app.models.gacha import GachaRoll
from app.models.listener import Listener
from app.models.project import Project
from app.models.target import Target
from app.models.user import User
from app.routers.auth import get_current_user
from app.schemas.target import DiscordForTarget
from app.services.listeners import add_listener, ensure_listener_name_free, merge_listeners, rename_listener
from app.services.target import get_target_prize_stats
from app.utils.short_code import share_path

router = APIRouter()


async def _mine(db: AsyncSession, user: User, lid: int) -> Listener:
    lis = await db.get(Listener, lid)
    if lis is None or lis.owner_id != user.id:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="メンバーが見つかりません")
    return lis


async def _pt_by_target(db: AsyncSession, tids: list) -> dict:
    if not tids:
        return {}
    rows = await db.execute(select(GachaRoll.target_id, func.coalesce(func.sum(GachaRoll.pt_spent), 0)).where(GachaRoll.target_id.in_(tids)).group_by(GachaRoll.target_id))
    return {t: int(v) for t, v in rows.all()}


def _person_url(lis: Listener) -> str:
    return f"/dl/all/{lis.dl_token}"


@router.get("/listeners")
async def list_listeners(include_archived: bool = False, user: User = Depends(get_current_user), db: AsyncSession = Depends(get_db)):
    """配信者の人の一覧。project_ids は有効な参加のプロジェクト、total_pt_spent は全部のプロジェクトの合計。"""
    q = select(Listener).where(Listener.owner_id == user.id)
    if not include_archived:
        q = q.where(Listener.is_archived == False)  # noqa: E712
    people = (await db.scalars(q.order_by(Listener.id))).all()
    joined: dict = {}
    tids_by: dict = {}
    if people:
        rows = (await db.execute(select(Target.listener_id, Target.project_id, Target.id, Target.is_archived).where(
            Target.listener_id.in_([p.id for p in people])))).all()
        for lid, pid, tid, arch in rows:
            tids_by.setdefault(lid, []).append(tid)
            if not arch:
                joined.setdefault(lid, []).append(pid)
    pt = await _pt_by_target(db, [t for v in tids_by.values() for t in v])
    return {"items": [{
        "id": p.id, "name": p.name, "is_archived": p.is_archived, "discord_channel_id": p.discord_channel_id,
        "project_ids": sorted(joined.get(p.id, [])), "total_pt_spent": sum(pt.get(t, 0) for t in tids_by.get(p.id, [])),
    } for p in people]}


class ListenerCreate(BaseModel):
    name: str = Field(..., min_length=1, max_length=255)
    discord: Optional[DiscordForTarget] = None  # Bot をつないだ配信者だけ。無ければ送り先を付けない


@router.post("/listeners", status_code=status.HTTP_201_CREATED)
async def create_listener(data: ListenerCreate, user: User = Depends(get_current_user), db: AsyncSession = Depends(get_db)):
    """共通の名簿に人を足す（利用者 2026-11-22 16:29）。どのプロジェクトにも参加させない。同じ名前の人がいれば止める。"""
    await ensure_listener_name_free(db, user.id, data.name)  # チャンネルを作る前に確かめる
    channel_id = guild_id = None
    if data.discord is not None:
        from app.routers.discord_bot import channel_for
        channel_id, guild_id = await channel_for(db, user, data.name, data.discord)
    lis = await add_listener(db, user.id, data.name)
    lis.discord_channel_id = channel_id
    lis.discord_guild_id = guild_id
    await db.commit()
    return {"id": lis.id, "name": lis.name, "is_archived": False, "discord_channel_id": lis.discord_channel_id,
            "project_ids": [], "total_pt_spent": 0}


@router.get("/listeners/{lid}")
async def get_listener(lid: int, user: User = Depends(get_current_user), db: AsyncSession = Depends(get_db)):
    lis = await _mine(db, user, lid)
    rows = (await db.execute(select(Target, Project.name).join(Project, Project.id == Target.project_id)
                             .where(Target.listener_id == lis.id).order_by(Target.created_at.desc()))).all()
    pt = await _pt_by_target(db, [t.id for t, _ in rows])
    parts = []
    for t, pname in rows:
        st = await get_target_prize_stats(db, t.id)
        parts.append({"target_id": t.id, "project_id": t.project_id, "project_name": pname, "is_archived": t.is_archived,
                      "dl_url": None if t.is_archived else f"/dl/{t.dl_token}",
                      "share_url": None if t.is_archived else share_path(t.short_code), "prize_count": st["prize_count"],
                      "total_pt_spent": pt.get(t.id, 0), "created_at": t.created_at})
    return {"id": lis.id, "name": lis.name, "is_archived": lis.is_archived, "discord_channel_id": lis.discord_channel_id,
            "dl_url": _person_url(lis), "share_url": share_path(lis.short_code), "total_pt_spent": sum(x["total_pt_spent"] for x in parts), "participations": parts}


class RenameBody(BaseModel):
    name: str = Field(..., min_length=1, max_length=255)


@router.patch("/listeners/{lid}")
async def rename(lid: int, data: RenameBody, user: User = Depends(get_current_user), db: AsyncSession = Depends(get_db)):
    lis = await _mine(db, user, lid)
    if lis.is_archived:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="アーカイブしたメンバーの名前は変えられません")
    await rename_listener(db, lis, data.name)
    await db.commit()
    return {"id": lis.id, "name": lis.name}


class MergeBody(BaseModel):
    other_id: int


@router.post("/listeners/{lid}/merge")
async def merge(lid: int, data: MergeBody, user: User = Depends(get_current_user), db: AsyncSession = Depends(get_db)):
    """other を lid にまとめる（配信者が選んだときだけ）。other はアーカイブになり、参加の記録とリンクはそのまま lid に付く。"""
    keep, other = await _mine(db, user, lid), await _mine(db, user, data.other_id)
    if keep.is_archived:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="アーカイブしたメンバーにはまとめられません")
    await merge_listeners(db, keep, other)
    await db.commit()
    return {"id": keep.id, "merged": other.id}


@router.post("/listeners/{lid}/archive")
async def archive(lid: int, user: User = Depends(get_current_user), db: AsyncSession = Depends(get_db)):
    """人をアーカイブ: 名前欄の検索に出なくなり、名前が空く。各プロジェクトの参加（リンク）はそのまま（設計案 4 章）。"""
    lis = await _mine(db, user, lid)
    lis.is_archived, lis.archived_at = True, datetime.now(timezone.utc)
    await db.commit()
    return {"id": lis.id, "is_archived": True}


@router.post("/listeners/{lid}/restore")
async def restore(lid: int, user: User = Depends(get_current_user), db: AsyncSession = Depends(get_db)):
    lis = await _mine(db, user, lid)
    await ensure_listener_name_free(db, lis.owner_id, lis.name, exclude_id=lis.id)
    lis.is_archived, lis.archived_at = False, None
    await db.commit()
    return {"id": lis.id, "is_archived": False}


@router.get("/dl-all/{token}")
async def person_links(token: str, db: AsyncSession = Depends(get_db)):
    """人ごとの受け取りリンク（D2、ログイン不要）: その人の有効な参加の受け取りリンクを並べる。"""
    lis = await db.scalar(select(Listener).where(Listener.dl_token == token))
    if lis is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="無効なダウンロードリンクです")
    owner = await db.get(User, lis.owner_id)
    rows = (await db.execute(select(Target, Project.name).join(Project, Project.id == Target.project_id)
                             .where(Target.listener_id == lis.id, Target.is_archived == False)  # noqa: E712
                             .order_by(Target.created_at.desc()))).all()
    return {"name": lis.name, "streamer_name": owner.username if owner else None, "links": [
        {"id": t.id, "project_name": pname, "streamer_name": owner.username if owner else None, "target_name": t.name,
         "file_count": None, "dl_url": f"/dl/{t.dl_token}", "status": "ok"} for t, pname in rows]}
