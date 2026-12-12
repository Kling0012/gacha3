"""
Authentication service for user registration and login.
"""
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import func, select, update
from sqlalchemy.orm.attributes import set_committed_value
from typing import Optional
from fastapi import HTTPException, status
from datetime import datetime, timezone, timedelta

from app.models.user import User
from app.utils.security import hash_password, verify_password, create_access_token
from app.config import settings
from app.schemas.ui_tour import new_account_tour


async def get_user_by_email(db: AsyncSession, email: str) -> Optional[User]:
    """Get a user by email address. 大文字と小文字は区別しない（同じ宛先で 2 つ目のアカウントを作らせない・大文字で打ってもログインできる）。
    既存の DB に大文字違いの行が既にある場合は、先に作られた方を返す。"""
    key = (email or "").strip().lower()
    result = await db.execute(
        select(User).where(func.lower(User.email) == key).order_by(User.id).limit(1)
    )
    return result.scalars().first()


async def get_user_by_id(db: AsyncSession, user_id: int) -> Optional[User]:
    """Get a user by ID."""
    result = await db.execute(select(User).where(User.id == user_id))
    return result.scalar_one_or_none()


async def create_user(
    db: AsyncSession,
    email: str,
    password: str,
    username: Optional[str] = None,
    commit: bool = True,
) -> User:
    """
    Create a new user.

    commit=False のときは flush だけして id を付け、確定は呼び出し側の commit に任せる
    （招待の使用済みの印と同じ取引で確定するため, #428）。

    Args:
        db: Database session
        email: User email
        password: Plain text password
        username: Optional username

    Returns:
        Created user instance
    """
    # Check if email already exists
    existing_user = await get_user_by_email(db, email)
    if existing_user:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="このメールアドレスは既に登録されています"
        )

    # Create user with hashed password
    hashed_password = hash_password(password)
    user = User(
        email=email,
        password_hash=hashed_password,
        username=username,
        site_role="normal",
        storage_quota_bytes=settings.DEFAULT_STORAGE_QUOTA_BYTES,
        ui_tour=new_account_tour(),  # 新しいアカウントだけ案内の申し出を出す（#350）
    )

    db.add(user)
    if not commit:
        await db.flush()
        return user
    await db.commit()
    await db.refresh(user)

    return user


async def check_account_lockout(user: User) -> None:
    """
    Check if account is locked due to too many failed attempts.

    Raises:
        HTTPException: If account is locked
    """
    if user.locked_until:
        if datetime.now(timezone.utc) < user.locked_until:
            remaining = user.locked_until - datetime.now(timezone.utc)
            remaining_minutes = int(remaining.total_seconds() / 60) + 1
            raise HTTPException(
                status_code=status.HTTP_429_TOO_MANY_REQUESTS,
                detail=f"アカウントがロックされています。{remaining_minutes}分後に再度お試しください。"
            )
        # Lockout expired, reset counter
        user.failed_login_attempts = 0
        user.locked_until = None


async def record_failed_login(db: AsyncSession, user: User) -> None:
    """
    Record a failed login attempt and lock account if threshold exceeded.
    """
    # DB の上で 1 つ足し、返った数で決める（同時に間違えても数え漏れない、#428）
    tries = (await db.execute(
        update(User).where(User.id == user.id)
        .values(failed_login_attempts=func.coalesce(User.failed_login_attempts, 0) + 1)
        .returning(User.failed_login_attempts)
        .execution_options(synchronize_session=False)
    )).scalar_one()
    set_committed_value(user, "failed_login_attempts", tries)

    if tries >= settings.MAX_LOGIN_ATTEMPTS:
        user.locked_until = datetime.now(timezone.utc) + timedelta(
            minutes=settings.LOCKOUT_DURATION_MINUTES
        )
        await db.commit()
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail=f"ログイン試行回数が上限を超えました。{settings.LOCKOUT_DURATION_MINUTES}分後に再度お試しください。"
        )

    await db.commit()


async def reset_failed_attempts(db: AsyncSession, user: User) -> None:
    """Reset failed login attempts after successful login."""
    user.failed_login_attempts = 0
    user.locked_until = None
    await db.commit()


async def authenticate_user(
    db: AsyncSession,
    email: str,
    password: str
) -> Optional[User]:
    """
    Authenticate a user by email and password.
    Includes lockout protection.

    Args:
        db: Database session
        email: User email
        password: Plain text password

    Returns:
        User if authentication successful, None otherwise
    """
    user = await get_user_by_email(db, email)

    if not user:
        return None

    # Check if account is locked
    await check_account_lockout(user)

    # パスキーを追加してパスワードを無効にした人・外部ログインだけの人（2026-11-24）はパスワードでは入れない
    if getattr(user, "password_disabled", False) or (user.password_hash or "").startswith("!"):
        return None

    if not verify_password(password, user.password_hash):
        await record_failed_login(db, user)
        return None

    if not user.is_active:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="アカウントが無効化されています"
        )

    # Reset failed attempts on successful login
    await reset_failed_attempts(db, user)

    return user


def generate_auth_token(user: User) -> str:
    """Generate JWT access token for a user.

    パスワードの版（token_version）を入れる。再設定・変更・無効化の後に
    古いトークンを使えないようにするため、使う時に照合する（#426）。
    """
    token_data = {"sub": user.id, "ver": user.token_version or 0}
    return create_access_token(token_data)
