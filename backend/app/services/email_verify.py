"""メールアドレスの確認コード（2026-11-24 設計案 v13、m-auth）。

6 桁のコードを HMAC で持ち（平文は残さない）、期限 EMAIL_VERIFY_EXPIRE_MINUTES・失敗 EMAIL_VERIFY_MAX_ATTEMPTS で失効。
user_id に紐づける。email は「確かめる宛先」（X でメールが返らない人が入力した宛先など。無ければ users.email）。
"""
import hashlib
import hmac
import secrets
from datetime import datetime, timedelta, timezone
from typing import Optional

from sqlalchemy import select, update
from sqlalchemy.orm.attributes import set_committed_value
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import settings
from app.models.billing import EmailVerification
from app.models.user import User


class VerifyError(Exception):
    def __init__(self, message: str):
        super().__init__(message)
        self.message = message


def _hash(code: str) -> str:
    return hmac.new(settings.SECRET_KEY.encode(), code.encode(), hashlib.sha256).hexdigest()


def _aware(dt: datetime) -> datetime:
    return dt.replace(tzinfo=timezone.utc) if dt.tzinfo is None else dt


async def issue(db: AsyncSession, user_id: int, email: Optional[str] = None) -> str:
    """前の生きているコードを無効にして新しいコードを作る。平文のコードを返す（メールに載せる）。"""
    now = datetime.now(timezone.utc)
    for v in (await db.execute(select(EmailVerification).where(
            EmailVerification.user_id == user_id, EmailVerification.used_at.is_(None)))).scalars():
        v.used_at = now
    code = f"{secrets.randbelow(1_000_000):06d}"
    db.add(EmailVerification(user_id=user_id, email=email, code_hash=_hash(code),
                             expires_at=now + timedelta(minutes=settings.EMAIL_VERIFY_EXPIRE_MINUTES)))
    await db.commit()
    return code


async def check(db: AsyncSession, user_id: int, code: str) -> EmailVerification:
    """合えば使用済みにして行を返す。合わなければ VerifyError。"""
    now = datetime.now(timezone.utc)
    v = (await db.execute(select(EmailVerification).where(
        EmailVerification.user_id == user_id, EmailVerification.used_at.is_(None),
    ).order_by(EmailVerification.id.desc()))).scalars().first()
    if v is None:
        raise VerifyError("確認コードが無効です。もう一度送信してください")
    if _aware(v.expires_at) < now:
        v.used_at = now
        await db.commit()
        raise VerifyError("確認コードの有効期限が切れています。もう一度送信してください")
    if not hmac.compare_digest(v.code_hash, _hash((code or "").strip())):
        # DB の上で 1 つ足し、返った数で決める（同時に間違えても数え漏れない、#428）
        tries = (await db.execute(
            update(EmailVerification).where(EmailVerification.id == v.id)
            .values(attempts=EmailVerification.attempts + 1)
            .returning(EmailVerification.attempts)
            .execution_options(synchronize_session=False)
        )).scalar_one()
        if tries >= settings.EMAIL_VERIFY_MAX_ATTEMPTS:
            await db.execute(update(EmailVerification).where(EmailVerification.id == v.id)
                             .values(used_at=now).execution_options(synchronize_session=False))
            await db.commit()
            raise VerifyError("試行回数が上限に達しました。もう一度送信してください")
        await db.commit()
        raise VerifyError("確認コードが正しくありません")
    # 使用済みの印は、まだ使っておらず回数の上限に届いていない時だけ（同じコードを同時に送っても 1 回だけ通す、#428）
    claimed = await db.execute(
        update(EmailVerification).where(
            EmailVerification.id == v.id,
            EmailVerification.used_at.is_(None),
            EmailVerification.attempts < settings.EMAIL_VERIFY_MAX_ATTEMPTS,
        ).values(used_at=now).execution_options(synchronize_session=False))
    if claimed.rowcount != 1:
        await db.rollback()
        raise VerifyError("確認コードが無効です。もう一度送信してください")
    await db.commit()
    set_committed_value(v, "used_at", now)
    return v


async def mark_verified(db: AsyncSession, user: User) -> bool:
    """確認済みにする。今回はじめて確認済みになったら True（特典の付与はこの時だけ）。"""
    if user.email_verified_at is not None:
        return False
    # まだ確認済みでない時だけ（同時に 2 回通っても「はじめて」は 1 回だけ、#428）
    now = datetime.now(timezone.utc)
    done = await db.execute(update(User).where(User.id == user.id, User.email_verified_at.is_(None))
                            .values(email_verified_at=now).execution_options(synchronize_session=False))
    await db.commit()
    if done.rowcount != 1:
        await db.refresh(user)
        return False
    set_committed_value(user, "email_verified_at", now)
    return True
