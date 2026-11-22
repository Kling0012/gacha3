"""「人」の層（D1）。名前の重複は配信者（プロジェクトの持ち主）の中で止める。名前で勝手にまとめない。"""
from datetime import datetime, timezone
from typing import Optional

from fastapi import HTTPException, status
from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.listener import Listener, ListenerPtEntry
from app.models.project import Project
from app.models.target import Target
from app.services.names import name_key


async def project_owner_id(db: AsyncSession, project_id: int) -> int:
    owner = await db.scalar(select(Project.created_by).where(Project.id == project_id))
    if owner is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="プロジェクトが見つかりません")
    return owner


async def find_same_listener(db: AsyncSession, owner_id: int, name: str, exclude_id: Optional[int] = None) -> Optional[Listener]:
    """有効な人のうち、空白・全角半角・大文字小文字の違いを除いて同じ名前の人。"""
    q = select(Listener).where(Listener.owner_id == owner_id, Listener.name_key == name_key(name), Listener.is_archived.is_(False))
    if exclude_id is not None:
        q = q.where(Listener.id != exclude_id)
    return (await db.scalars(q.order_by(Listener.id))).first()


async def ensure_listener_name_free(db: AsyncSession, owner_id: int, name: str, exclude_id: Optional[int] = None) -> None:
    if not name_key(name):
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail="メンバーの名前を入れてください")
    same = await find_same_listener(db, owner_id, name, exclude_id)
    if same is not None:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"「{same.name}」と同じ名前のメンバーがいます。その人を選ぶか、別の名前にしてください。",
        )


def new_listener(owner_id: int, name: str) -> Listener:
    return Listener(owner_id=owner_id, name=name, name_key=name_key(name), dl_token=Listener.generate_dl_token())


async def add_listener(db: AsyncSession, owner_id: int, name: str, *, check: bool = True) -> Listener:
    """人を作る（flush まで）。check=False は取り込み・端末のリンクなど、名前で人を探さない道（まとめない）。"""
    if check:
        await ensure_listener_name_free(db, owner_id, name)
    lis = new_listener(owner_id, name)
    db.add(lis)
    await db.flush()
    return lis


async def get_or_add_listener(db: AsyncSession, owner_id: int, name: str) -> Listener:
    """共通の名簿にいる同じ名前の人を返し、いなければ作る（参加者を足す・取り込み、2026-11-22）。
    名前は配信者の中で 1 人だけ（同名は作れない）なので、同じ名前＝同じ人として扱う。"""
    same = await find_same_listener(db, owner_id, name)
    if same is not None:
        return same
    return await add_listener(db, owner_id, name)


async def rename_listener(db: AsyncSession, lis: Listener, name: str) -> Listener:
    """人の名前を変え、その人の有効な参加の記録（targets）の名前もそろえる。"""
    await ensure_listener_name_free(db, lis.owner_id, name, exclude_id=lis.id)
    lis.name, lis.name_key = name, name_key(name)
    await db.execute(update(Target).where(Target.listener_id == lis.id, Target.is_archived.is_(False)).values(name=name))
    return lis


async def merge_listeners(db: AsyncSession, keep: Listener, other: Listener) -> Listener:
    """配信者が選んだときだけ: other の参加の記録を keep に寄せ、other はアーカイブ（消さない）。
    各プロジェクトの記録・受け取りリンクはそのまま。送り先は keep に無ければ other の物を引き継ぐ。"""
    if keep.id == other.id or keep.owner_id != other.owner_id:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="同じ配信者の別の人を選んでください")
    await db.execute(update(Target).where(Target.listener_id == other.id).values(listener_id=keep.id))
    await db.execute(update(ListenerPtEntry).where(ListenerPtEntry.listener_id == other.id).values(listener_id=keep.id))
    if not keep.discord_channel_id and other.discord_channel_id:
        keep.discord_channel_id = other.discord_channel_id
    other.discord_channel_id = None
    other.is_archived, other.archived_at = True, datetime.now(timezone.utc)
    return keep


async def join_project(db: AsyncSession, project_id: int, lis: Listener) -> Target:
    """その人がこのプロジェクトに初めて出るとき、参加の記録を作る（人は作らない）。既にあればそれを返す。"""
    t = await db.scalar(select(Target).where(Target.project_id == project_id, Target.listener_id == lis.id, Target.is_archived.is_(False)))
    if t is not None:
        return t
    t = Target(project_id=project_id, name=lis.name, dl_token=Target.generate_dl_token(), listener_id=lis.id)
    db.add(t)
    await db.flush()
    return t
