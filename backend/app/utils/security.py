"""
Security utilities for password hashing and JWT token handling.
"""
from datetime import datetime, timedelta, timezone
from typing import Optional
import secrets
import jwt
from jwt.exceptions import InvalidTokenError
from passlib.context import CryptContext
from app.config import settings


# Password hashing context
# Use bcrypt with truncate_error=False to handle long passwords
pwd_context = CryptContext(
    schemes=["bcrypt"],
    deprecated="auto",
    bcrypt__rounds=12
)

# Maximum password length in characters (not bytes) to avoid bcrypt truncation issues
_MAX_PASSWORD_CHARS = 64


def _truncate_password(password: str) -> str:
    """
    Truncate password to a safe length before bcrypt hashing.
    Operates on Unicode characters (not raw bytes) to avoid splitting
    multi-byte characters mid-sequence.
    """
    return password[:_MAX_PASSWORD_CHARS]


def hash_password(password: str) -> str:
    """Hash a plain text password."""
    return pwd_context.hash(_truncate_password(password))


def verify_password(plain_password: str, hashed_password: str) -> bool:
    """Verify a plain text password against a hashed password."""
    return pwd_context.verify(_truncate_password(plain_password), hashed_password)


def create_access_token(data: dict, expires_delta: Optional[timedelta] = None) -> str:
    """
    Create a short-lived JWT access token.

    Args:
        data: The data to encode in the token (usually user_id)
        expires_delta: Optional custom expiration time

    Returns:
        Encoded JWT token string
    """
    to_encode = data.copy()

    # Convert 'sub' to string if it's an integer (JWT requirement)
    if "sub" in to_encode and isinstance(to_encode["sub"], int):
        to_encode["sub"] = str(to_encode["sub"])

    if expires_delta:
        expire = datetime.now(timezone.utc) + expires_delta
    else:
        expire = datetime.now(timezone.utc) + timedelta(minutes=settings.ACCESS_TOKEN_EXPIRE_MINUTES)

    to_encode.update({"exp": expire, "type": "access"})
    encoded_jwt = jwt.encode(
        to_encode,
        settings.SECRET_KEY,
        algorithm=settings.ALGORITHM
    )

    return encoded_jwt


def create_refresh_token(user_id: int, token_version: int = 0) -> str:
    """
    Create a long-lived refresh token.

    Args:
        user_id: The user's ID
        token_version: The user's current token version. Compared on use so that
            password changes invalidate tokens issued before the change.

    Returns:
        Encoded JWT refresh token string
    """
    expire = datetime.now(timezone.utc) + timedelta(days=settings.REFRESH_TOKEN_EXPIRE_DAYS)
    payload = {
        "sub": str(user_id),
        "exp": expire,
        "type": "refresh",
        "ver": token_version,
        # Add a random jti (JWT ID) to allow token revocation in the future
        "jti": secrets.token_hex(16),
    }
    return jwt.encode(payload, settings.SECRET_KEY, algorithm=settings.ALGORITHM)


def decode_access_token(token: str) -> Optional[dict]:
    """
    Decode and validate a JWT access token.

    Args:
        token: The JWT token string

    Returns:
        Decoded token payload or None if invalid
    """
    try:
        payload = jwt.decode(
            token,
            settings.SECRET_KEY,
            algorithms=[settings.ALGORITHM]
        )
        # Reject refresh tokens used as access tokens
        if payload.get("type") == "refresh":
            return None
        # Convert 'sub' back to integer if it's a string
        if "sub" in payload and isinstance(payload["sub"], str):
            try:
                payload["sub"] = int(payload["sub"])
            except ValueError:
                pass
        return payload
    except InvalidTokenError:
        return None


# 版（ver）を持たない旧トークンを通す期限。この変更より前に配ったトークンには
# 版が無いため、配布済みのセッションを急に切らないよう移行期間を設ける。
# この時刻を過ぎたら、版を持たないトークンはアクセスにも更新にも使えない（#426）。
LEGACY_TOKEN_GRACE_ENDS_AT = datetime(2026, 12, 19, 0, 0, tzinfo=timezone.utc)


def token_version_matches(payload: dict, user) -> bool:
    """トークンの版が利用者の今の版と合うか。

    版を持つトークンは、パスワードの再設定・変更・無効化で版が上がった後に
    合わなくなり、使えなくなる（#426）。版を持たない旧トークンは、上の
    移行期限までだけ通す（期限後はデプロイ済みのセッションも失効する）。
    """
    version = payload.get("ver")
    if version is None:
        return datetime.now(timezone.utc) < LEGACY_TOKEN_GRACE_ENDS_AT
    return version == (user.token_version or 0)


def decode_refresh_token(token: str) -> Optional[dict]:
    """
    Decode and validate a JWT refresh token.

    Args:
        token: The JWT refresh token string

    Returns:
        Decoded token payload or None if invalid
    """
    try:
        payload = jwt.decode(
            token,
            settings.SECRET_KEY,
            algorithms=[settings.ALGORITHM]
        )
        if payload.get("type") != "refresh":
            return None
        if "sub" in payload and isinstance(payload["sub"], str):
            try:
                payload["sub"] = int(payload["sub"])
            except ValueError:
                pass
        return payload
    except InvalidTokenError:
        return None
