"""ログインなしの端末の受け取りリンク（#389、Q3 A）。

持ち主は端末ごとのゲスト（users.is_guest）。端末の目印は sha256 だけを guest_key_hash と projects.local_key に持つ。
リンク（targets）は最初に出した時から GUEST_LINK_DAYS 日で期限が切れる。預かった量は targets.guest_bytes に数える。
期限が切れたリンクは 410 を返し、定期の後始末で記録・配布を消す（量が 0 ＝ 消し終えた印）。生きているリンクが
残っていないイベントは景品・テキストの項目も消す。リンクの行は 410 を返すために残す。
ログインした人のリンクは期限が NULL・量が 0 なので、ここの上限も期限も後始末も効かない。
"""
import asyncio
import hashlib
import logging
import secrets
from datetime import datetime, timedelta, timezone
from typing import Optional

from fastapi import HTTPException, Request, status
from sqlalchemy import delete, func, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import settings
from app.middleware.rate_limit import check_rate_limit
from app.models.distribution import Distribution, DistributionBonusUse
from app.models.file import File
from app.models.gacha import (DeferredPityGrant, GachaDraw, GachaDrawItem, GachaDrawLog, GachaPityGrant, GachaPrize, GachaRoll,
                              GachaSet, GachaTargetTally, PrizeFileOverride)
from app.models.listener import Listener
from app.models.prize_tag import PrizeTag
from app.models.project import Project
from app.models.target import Target
from app.models.user import User

log = logging.getLogger(__name__)
ROW_BYTES = 64  # 記録 1 行を預かる量の目安
RATE_DETAIL = "受け取りリンクの発行の回数が上限に達しました。しばらく待ってからもう一度お試しください"


def key_hash(device_key: str) -> str:
    return hashlib.sha256(device_key.encode()).hexdigest()


def text_bytes(*parts: Optional[str]) -> int:
    return sum(len(p.encode("utf-8")) for p in parts if p)


def now() -> datetime:
    return datetime.now(timezone.utc)


def new_expiry() -> datetime:
    return now() + timedelta(days=settings.GUEST_LINK_DAYS)


def _aware(dt: datetime) -> datetime:
    return dt if dt.tzinfo else dt.replace(tzinfo=timezone.utc)  # SQLite は時差を落として返す


def expired(target: Target, at: Optional[datetime] = None) -> bool:
    return target.expires_at is not None and _aware(target.expires_at) <= (at or now())


def iso(dt: Optional[datetime]) -> Optional[str]:
    return _aware(dt).isoformat() if dt else None


def refuse_expired(target: Optional[Target]) -> None:
    """期限の切れたリンクの受け取りの口は、中身を出さずに 410。"""
    if target is not None and expired(target):
        raise HTTPException(status_code=status.HTTP_410_GONE, detail="期限切れです")


def live():
    """期限の無いリンクか、期限前のリンク。"""
    return Target.expires_at.is_(None) | (Target.expires_at > now())


async def find_guest(db: AsyncSession, key: str) -> Optional[User]:
    return await db.scalar(select(User).where(User.guest_key_hash == key))


async def add_guest(db: AsyncSession, key: str) -> User:
    # メールは届かない予約済みの名前（RFC 2606）。パスワードは「!」で始めて、パスワードでは入れない形にする。
    # 名前は空（受け取りページは既定の「配信者」と出す）
    u = User(email=f"guest-{secrets.token_hex(12)}@guest.example", password_hash="!" + secrets.token_urlsafe(24),
             is_guest=True, guest_key_hash=key, password_disabled=True)
    db.add(u)
    await db.flush()
    return u


async def check_rate(request: Request, key: str, new_link: bool) -> None:
    """新しいリンクの作成と、既にあるリンクへの追加を別に数える。端末ごと・IP ごとのどちらかを超えたら 429。"""
    prefix, limit = ("guest-create", settings.GUEST_CREATE_PER_HOUR) if new_link else ("guest-append", settings.GUEST_APPEND_PER_HOUR)
    await check_rate_limit(request, limit, prefix, 3600, detail=RATE_DETAIL)
    await check_rate_limit(request, limit, prefix + "-device", 3600, ident=key, detail=RATE_DETAIL)


async def device_bytes(db: AsyncSession, owner_id: int) -> int:
    return int(await db.scalar(select(func.coalesce(func.sum(Target.guest_bytes), 0))
                               .join(Project, Project.id == Target.project_id).where(Project.created_by == owner_id)))


async def site_bytes(db: AsyncSession) -> int:
    return int(await db.scalar(select(func.coalesce(func.sum(Target.guest_bytes), 0)).where(Target.expires_at.isnot(None))))


async def check_room(db: AsyncSession, owner_id: Optional[int], adding: int) -> None:
    """端末ごとの上限を超えるなら 413、サイト全体のゲストの合計を超えるなら 503。"""
    current_device = await device_bytes(db, owner_id) if owner_id is not None else 0
    if current_device + adding > settings.GUEST_DEVICE_BYTES:
        raise HTTPException(status_code=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
                            detail="この端末で預けられる量の上限を超えました。ログインすると上限なしで残せます")
    if await site_bytes(db) + adding > settings.GUEST_SITE_BYTES:
        raise HTTPException(status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                            detail="ログインなしの受け取りリンクの受け付けを止めています。ログインすると発行できます")


async def purge_target(db: AsyncSession, target: Target) -> None:
    """そのリンクの記録と配布を消し、預かった量を 0 にする。リンクの行は 410 を返すために残す。"""
    tid = target.id
    for m in (GachaDrawLog, GachaRoll, GachaDrawItem, GachaPityGrant, DeferredPityGrant, GachaTargetTally,
              PrizeFileOverride, DistributionBonusUse, Distribution, GachaDraw):
        await db.execute(delete(m).where(m.target_id == tid))
    target.guest_bytes = 0


async def purge_project_items(db: AsyncSession, project_id: int) -> None:
    """生きているリンクが残っていないゲストのイベントの、景品・等級・ガチャ・テキストの項目を消す。"""
    set_ids = select(GachaSet.id).where(GachaSet.project_id == project_id)
    await db.execute(delete(GachaPrize).where(GachaPrize.gacha_set_id.in_(set_ids)))
    await db.execute(delete(PrizeTag).where(PrizeTag.project_id == project_id))
    await db.execute(delete(GachaSet).where(GachaSet.project_id == project_id))
    await db.execute(delete(File).where(File.project_id == project_id, File.file_type == "text"))


async def purge_expired(db: AsyncSession, at: Optional[datetime] = None) -> int:
    """期限の切れたゲストのリンクの中身を消す（定期の後始末）。持ち主がゲストでない物には触れない。"""
    at = at or now()
    targets = (await db.scalars(select(Target).join(Project, Project.id == Target.project_id).join(User, User.id == Project.created_by)
                                .where(User.is_guest.is_(True), Target.expires_at <= at, Target.guest_bytes > 0))).all()
    for t in targets:
        await purge_target(db, t)
    for pid in {t.project_id for t in targets}:
        alive = await db.scalar(select(func.count()).select_from(Target).where(
            Target.project_id == pid, Target.expires_at.is_(None) | (Target.expires_at > at)))
        if not alive:
            await purge_project_items(db, pid)
    await db.commit()
    return len(targets)


def _held(q):
    """後始末の前のゲストのリンク（量が 0 なら消し終えている）。"""
    return (q.join(Project, Project.id == Target.project_id).join(User, User.id == Project.created_by)
            .where(User.is_guest.is_(True), Target.guest_bytes > 0))


def _row(t: Target, at: datetime) -> dict:
    return {"id": t.id, "created_at": iso(t.created_at), "bytes": int(t.guest_bytes), "expires_at": iso(t.expires_at),
            "expired": expired(t, at)}


async def held_page(db: AsyncSession, page: int, page_size: int) -> dict:
    """サイト管理の預かり分（#417）: 合計と、新しい順の 1 ページ。"""
    count, total = (await db.execute(_held(select(func.count(Target.id), func.coalesce(func.sum(Target.guest_bytes), 0))
                                           .select_from(Target)))).one()
    rows = (await db.scalars(_held(select(Target)).order_by(Target.id.desc()).offset((page - 1) * page_size).limit(page_size))).all()
    at = now()
    return {"count": int(count), "total_bytes": int(total), "page": page, "page_size": page_size, "items": [_row(t, at) for t in rows]}


async def stop(db: AsyncSession, target_id: int) -> Optional[dict]:
    """そのリンクだけ期限切れにする（#417）。中身は消さず、期限切れの後始末に任せる。預かり中のゲストのリンクでなければ None。"""
    t = await db.scalar(_held(select(Target)).where(Target.id == target_id))
    if t is None:
        return None
    if not expired(t):
        t.expires_at = now()
        await db.commit()
    return _row(t, now())


async def claim(db: AsyncSession, user: User, device_key: str) -> Optional[int]:
    """端末のゲストの生きているリンクを、イベントごと user のアカウントへ移し、期限と上限を外す。
    期限の切れたリンクは移さない（中身を消してゲストの別のイベントに残す）。移す物が無ければ None。"""
    key = key_hash(device_key)
    guest = await find_guest(db, key)
    project = await db.scalar(select(Project).where(Project.created_by == guest.id, Project.local_key == key)) if guest else None
    if project is None:
        return None
    at = now()
    targets = (await db.scalars(select(Target).where(Target.project_id == project.id))).all()
    alive = [t for t in targets if not expired(t, at)]
    if not alive:
        return None
    gone = [t for t in targets if expired(t, at)]
    if gone:
        rest = Project(name="端末のガチャ", created_by=guest.id, is_public=False, allow_search=False)
        db.add(rest)
        await db.flush()
        for t in gone:
            await purge_target(db, t)
            t.project_id = rest.id
    # その人に同じ端末のイベントが既にあれば、移した方は別のイベントとして残す
    mine = await db.scalar(select(Project.id).where(Project.created_by == user.id, Project.local_key == device_key))
    project.created_by = user.id
    if mine:
        project.local_key, project.name = None, "ログイン前の端末のガチャ"
    else:
        project.local_key = device_key  # ログインした人の端末のイベントと同じ形（今まで通り）
    for t in alive:
        t.expires_at, t.guest_bytes = None, 0
    await db.execute(update(Listener).where(Listener.id.in_([t.listener_id for t in alive if t.listener_id])).values(owner_id=user.id))
    await db.execute(update(File).where(File.project_id == project.id).values(owner_id=user.id, uploaded_by=user.id))
    await db.commit()
    return project.id


async def cleanup_loop() -> None:
    from app.database import async_session_maker
    while True:
        try:
            async with async_session_maker() as db:
                n = await purge_expired(db)
            if n:
                log.info("expired guest links purged: %d", n)
        except asyncio.CancelledError:
            raise
        except Exception as e:  # 表がまだ無い（migration 前）など。次の周回でやり直す
            log.warning("guest links cleanup failed: %s", type(e).__name__)
        await asyncio.sleep(settings.GUEST_CLEANUP_SECONDS)
