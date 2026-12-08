"""ログインなしの端末の受け取りリンク（#389、Q3 A）。

持ち主は端末ごとのゲスト（users.is_guest）。端末の目印は sha256 だけを guest_key_hash と projects.local_key に持つ。
リンク（targets）は最初に出した時から GUEST_LINK_DAYS 日で期限が切れる。預かった量は targets.guest_bytes に数える。
ログインした人のリンクは期限が NULL・量が 0 なので、ここの上限も期限も効かない。
"""
import hashlib
import secrets
from datetime import datetime, timedelta, timezone
from typing import Optional

from fastapi import HTTPException, Request, status
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import settings
from app.middleware.rate_limit import check_rate_limit
from app.models.project import Project
from app.models.target import Target
from app.models.user import User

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


def live():
    """期限の無いリンクか、期限前のリンク。"""
    return Target.expires_at.is_(None) | (Target.expires_at > now())


async def find_guest(db: AsyncSession, key: str) -> Optional[User]:
    return await db.scalar(select(User).where(User.guest_key_hash == key))


async def add_guest(db: AsyncSession, key: str) -> User:
    # メールは届かない予約済みの名前（RFC 2606）。パスワードは「!」で始めて、パスワードでは入れない形にする
    u = User(email=f"guest-{secrets.token_hex(12)}@guest.example", password_hash="!" + secrets.token_urlsafe(24),
             username="ゲスト", is_guest=True, guest_key_hash=key, password_disabled=True)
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


async def check_room(db: AsyncSession, owner_id: int, adding: int) -> None:
    """端末ごとの上限を超えるなら 413、サイト全体のゲストの合計を超えるなら 503。"""
    if await device_bytes(db, owner_id) + adding > settings.GUEST_DEVICE_BYTES:
        raise HTTPException(status_code=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
                            detail="この端末で預けられる量の上限を超えました。ログインすると上限なしで残せます")
    if await site_bytes(db) + adding > settings.GUEST_SITE_BYTES:
        raise HTTPException(status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                            detail="ログインなしの受け取りリンクの受け付けを止めています。ログインすると発行できます")
