"""
Authentication router for user registration, login, and profile.
"""
from fastapi import APIRouter, Depends, HTTPException, status, Response, Request
from fastapi.security import HTTPBearer, HTTPAuthorizationCredentials
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, update
from sqlalchemy.orm import selectinload
from typing import Optional, List
from datetime import datetime, timezone, timedelta
from pydantic import BaseModel, EmailStr, ConfigDict, Field
import hmac
import secrets

from app.config import settings
from app.database import get_db
from app.models.user import User
from app.models.invitation import InvitationToken
from app.models.password_reset import PasswordResetToken
from app.schemas.user import (
    UserCreate,
    UserLogin,
    UserResponse,
    AuthResponse,
)
from app.schemas.ui_tour import UiTour, size_ok
from app.services.auth import (
    create_user,
    authenticate_user,
    generate_auth_token,
    get_user_by_id,
    get_user_by_email
)
from app.utils.security import decode_access_token, decode_upload_token, decode_refresh_token, create_refresh_token, hash_password
from app.services.email import send_password_reset_email, send_invitation_email
from app.middleware.rate_limit import check_rate_limit


router = APIRouter()
security = HTTPBearer()

# Cookie settings
COOKIE_NAME = "access_token"
REFRESH_COOKIE_NAME = "refresh_token"
AUTH_HINT_COOKIE_NAME = "auth_hint"
COOKIE_MAX_AGE = settings.ACCESS_TOKEN_EXPIRE_MINUTES * 60  # Convert to seconds
REFRESH_COOKIE_MAX_AGE = settings.REFRESH_TOKEN_EXPIRE_DAYS * 24 * 60 * 60


def set_auth_hint_cookie(response: Response) -> None:
    """Set a non-sensitive login hint cookie for client-side boot optimization."""
    response.set_cookie(
        key=AUTH_HINT_COOKIE_NAME,
        value="1",
        max_age=COOKIE_MAX_AGE,
        httponly=False,
        secure=settings.ENVIRONMENT == "production",
        samesite="lax",
        path="/",
    )


def set_auth_cookie(response: Response, token: str) -> None:
    """Set HttpOnly cookie with short-lived JWT access token."""
    response.set_cookie(
        key=COOKIE_NAME,
        value=token,
        max_age=COOKIE_MAX_AGE,
        httponly=True,
        secure=settings.ENVIRONMENT == "production",
        samesite="lax",
        path="/",
    )
    set_auth_hint_cookie(response)


def set_refresh_cookie(response: Response, token: str) -> None:
    """Set HttpOnly cookie with long-lived refresh token."""
    response.set_cookie(
        key=REFRESH_COOKIE_NAME,
        value=token,
        max_age=REFRESH_COOKIE_MAX_AGE,
        httponly=True,
        secure=settings.ENVIRONMENT == "production",
        samesite="lax",
        path="/api/auth/refresh",  # Restrict to refresh endpoint only
    )


def clear_auth_cookie(response: Response) -> None:
    """Clear the auth cookies."""
    response.delete_cookie(
        key=COOKIE_NAME,
        httponly=True,
        secure=settings.ENVIRONMENT == "production",
        samesite="lax",
        path="/",
    )
    response.delete_cookie(
        key=REFRESH_COOKIE_NAME,
        httponly=True,
        secure=settings.ENVIRONMENT == "production",
        samesite="lax",
        path="/api/auth/refresh",
    )
    response.delete_cookie(
        key=AUTH_HINT_COOKIE_NAME,
        httponly=False,
        secure=settings.ENVIRONMENT == "production",
        samesite="lax",
        path="/",
    )


async def _resolve_user_from_payload(
    payload: Optional[dict],
    db: AsyncSession,
) -> User:
    """Resolve and validate the User referenced by a decoded JWT payload."""
    if payload is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="無効なトークンです",
        )

    user_id: Optional[int] = payload.get("sub")
    if user_id is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="無効なトークンです",
        )

    user = await get_user_by_id(db, user_id)
    if user is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="ユーザーが見つかりません",
        )

    if not user.is_active:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="アカウントが無効化されています"
        )
    if user.is_guest:  # ログインなしの端末の持ち主（#389）はログインできない
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="ユーザーが見つかりません",
        )

    return user


async def get_current_user(
    request: Request,
    db: AsyncSession = Depends(get_db)
) -> User:
    """
    Dependency to get the current authenticated user from JWT token.
    Supports both cookie and bearer token authentication (access tokens only).
    """
    # Try cookie first
    token = request.cookies.get(COOKIE_NAME)

    # Fall back to bearer token
    if not token:
        credentials = await HTTPBearer(auto_error=False)(request)
        if credentials:
            token = credentials.credentials

    if not token:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="認証が必要です",
        )

    payload = decode_access_token(token)
    return await _resolve_user_from_payload(payload, db)


async def get_current_upload_user(
    request: Request,
    db: AsyncSession = Depends(get_db)
) -> User:
    """
    Dependency for file upload routes.
    Accepts the standard HttpOnly access_token cookie or a Bearer token of
    type "access" or "upload".
    """
    cookie_token = request.cookies.get(COOKIE_NAME)
    if cookie_token:
        payload = decode_access_token(cookie_token)
    else:
        credentials = await HTTPBearer(auto_error=False)(request)
        if not credentials:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="認証が必要です",
            )
        token = credentials.credentials
        payload = decode_access_token(token) or decode_upload_token(token)

    return await _resolve_user_from_payload(payload, db)


async def get_current_user_optional(
    request: Request,
    db: AsyncSession = Depends(get_db)
) -> Optional[User]:
    """
    Dependency to get the current user if authenticated, otherwise None.
    """
    try:
        return await get_current_user(request, db)
    except HTTPException:
        return None


async def get_current_super_admin(
    current_user: User = Depends(get_current_user)
) -> User:
    """
    Dependency to verify that the current user is a super admin.
    """
    if current_user.site_role != "super_admin":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="この操作にはサイト管理者権限が必要です"
        )
    return current_user


async def get_super_admin_or_404(
    current_user: Optional[User] = Depends(get_current_user_optional)
) -> User:
    """入口を見せないサイト管理の口（#417）: サイト管理者以外には、無い口と同じ 404 を返す。"""
    if current_user is None or current_user.site_role != "super_admin":
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Not Found")
    return current_user


# ==================== Registration ====================

class RegisterRequest(BaseModel):
    """招待なしの一般登録リクエスト。"""
    email: EmailStr
    password: str
    username: Optional[str] = Field(None, max_length=100)  # users.username は 100 文字（#493）
    agree_terms: bool = False  # 利用規約・プライバシーポリシーへの同意。true でないと登録しない


@router.get("/registration")
async def get_registration_status():
    """Return whether registration is currently open."""
    return {"open": settings.OPEN_REGISTRATION}


@router.post("/register", response_model=AuthResponse, status_code=status.HTTP_201_CREATED)
async def register(
    request: Request,
    response: Response,
    data: RegisterRequest,
    db: AsyncSession = Depends(get_db)
):
    """
    Register a new user without an invitation.

    OPEN_REGISTRATION が false の間は 403 で拒否する。
    招待経由の登録 (/invite/register) はこの設定の影響を受けない。
    """
    # 同じ IP から 1 分に REGISTER_RATE_LIMIT_PER_MINUTE 回まで（招待の登録とは別に数える）
    await check_rate_limit(request, settings.REGISTER_RATE_LIMIT_PER_MINUTE, "open_register")
    if not settings.OPEN_REGISTRATION:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="新規登録は受け付けていません"
        )

    if not data.agree_terms:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="利用規約とプライバシーポリシーに同意してください"
        )

    if len(data.password) < 8:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="パスワードは8文字以上で入力してください"
        )
    if len(data.password) > 100:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="パスワードは100文字以下で入力してください"
        )

    existing_user = await get_user_by_email(db, str(data.email))
    if existing_user:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="このメールアドレスは既に使用されています"
        )

    user = await create_user(
        db=db,
        email=str(data.email),
        password=data.password,
        username=data.username
    )
    user.terms_agreed_at = datetime.now(timezone.utc)
    await db.commit()
    await db.refresh(user)

    access_token = generate_auth_token(user)
    refresh_token = create_refresh_token(user.id)
    set_auth_cookie(response, access_token)
    set_refresh_cookie(response, refresh_token)

    return AuthResponse(
        access_token=access_token,
        token_type="bearer",
        user=UserResponse.model_validate(user)
    )


# ==================== Login/Logout ====================

@router.post("/login", response_model=AuthResponse)
async def login(
    response: Response,
    credentials: UserLogin,
    db: AsyncSession = Depends(get_db)
):
    """
    Login with email and password.

    Sets JWT token in HttpOnly cookie and returns user info.
    """
    user = await authenticate_user(
        db=db,
        email=credentials.email,
        password=credentials.password
    )

    if not user:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="メールアドレスまたはパスワードが正しくありません",
        )

    access_token = generate_auth_token(user)
    refresh_token = create_refresh_token(user.id)
    set_auth_cookie(response, access_token)
    set_refresh_cookie(response, refresh_token)

    return AuthResponse(
        access_token=access_token,
        token_type="bearer",
        user=UserResponse.model_validate(user)
    )


@router.post("/refresh")
async def refresh_token(
    request: Request,
    response: Response,
    db: AsyncSession = Depends(get_db)
):
    """
    Issue a new access token using a valid refresh token.
    The refresh token must be present in the HttpOnly cookie.
    """
    token = request.cookies.get(REFRESH_COOKIE_NAME)
    if not token:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="リフレッシュトークンがありません",
        )

    payload = decode_refresh_token(token)
    if payload is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="無効または期限切れのリフレッシュトークンです",
        )

    user_id = payload.get("sub")
    from app.services.auth import get_user_by_id
    user = await get_user_by_id(db, user_id)
    if not user or not user.is_active:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="ユーザーが見つかりません",
        )

    new_access_token = generate_auth_token(user)
    set_auth_cookie(response, new_access_token)

    return {"access_token": new_access_token, "token_type": "bearer"}


@router.post("/logout")
async def logout(
    response: Response
):
    """
    Logout by clearing the auth cookie.
    """
    clear_auth_cookie(response)
    return {"message": "ログアウトしました"}


@router.get("/me", response_model=dict)
async def get_me(
    current_user: User = Depends(get_current_user)
):
    """
    Get the current authenticated user's info.
    """
    return {
        "user": UserResponse.model_validate(current_user)
    }


@router.patch("/me/ui-tour")
async def set_ui_tour(data: UiTour, current_user: User = Depends(get_current_user),
                      db: AsyncSession = Depends(get_db)):
    """画面の上の案内の進み具合を丸ごと置き換える（#350）。自分の分だけ。"""
    v = data.stored()
    if not size_ok(v):
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail="案内の記録が大きすぎます")
    current_user.ui_tour = v
    await db.commit()
    return {"ui_tour": v}


# ==================== Invitation Registration ====================

# サイト管理者の招待を作った人が、もうサイト管理者でない・止められた・消された時（#494）
INVITE_CREATOR_GONE = "この招待は使えなくなりました。招待した人にもう一度招待を頼んでください"

def _mask_email(email: str) -> str:
    """Return a masked version like t***@example.com"""
    try:
        local, domain = email.split("@", 1)
        if len(local) <= 1:
            return f"{local}***@{domain}"
        return f"{local[0]}{'*' * (len(local) - 1)}@{domain}"
    except Exception:
        return "***"


class InviteValidateResponse(BaseModel):
    valid: bool
    site_role: str
    expires_at: datetime
    invite_email: Optional[str] = None  # マスクされたメールアドレス
    has_email: bool = False  # 招待にメールが設定されているか
    message: Optional[str] = None

    class Config:
        from_attributes = True


class InviteRegisterRequest(BaseModel):
    token: str
    password: str
    email: Optional[EmailStr] = None  # 招待にメールがない場合に必要
    username: Optional[str] = Field(None, max_length=100)  # users.username は 100 文字（#493）
    agree_terms: bool = False  # 利用規約・プライバシーポリシーへの同意。true でないと登録しない


class UserInvitationCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    invite_email: Optional[EmailStr] = None  # 任意：未設定なら登録画面で入力させる
    expires_in_days: int = 7


class AdminInvitationCreate(BaseModel):
    """Super admin 用招待作成。site_role を指定可能（cookie認証で発行者を正確に記録）。"""
    model_config = ConfigDict(extra="forbid")

    site_role: str = "normal"  # normal / super_admin
    invite_email: Optional[EmailStr] = None  # 任意：未設定ならURL-only
    expires_in_days: int = 7


class InvitationResponse(BaseModel):
    id: int
    token: str
    site_role: str
    invite_email: Optional[str] = None
    created_by: int
    expires_at: datetime
    used_at: Optional[datetime] = None
    used_by: Optional[int] = None
    created_at: datetime
    invite_url: str

    class Config:
        from_attributes = True


class InvitationListResponse(BaseModel):
    id: int
    token: str
    site_role: str
    invite_email: Optional[str] = None
    created_by_email: str
    expires_at: datetime
    used_at: Optional[datetime] = None
    used_by_email: Optional[str] = None
    created_at: datetime
    is_used: bool
    is_expired: bool

    class Config:
        from_attributes = True


def _is_expired(expires_at: datetime) -> bool:
    comparable = expires_at.replace(tzinfo=timezone.utc) if expires_at.tzinfo is None else expires_at
    return datetime.now(timezone.utc) > comparable


def _invite_url(token: str) -> str:
    return f"{settings.FRONTEND_URL}/invite?token={token}"


def _invitation_list_response(invitation: InvitationToken) -> InvitationListResponse:
    return InvitationListResponse(
        id=invitation.id,
        token=invitation.token,
        site_role=invitation.site_role,
        invite_email=invitation.invite_email,
        created_by_email=invitation.creator.email if invitation.creator else "Unknown",
        expires_at=invitation.expires_at,
        used_at=invitation.used_at,
        used_by_email=invitation.used_user.email if invitation.used_user else None,
        created_at=invitation.created_at,
        is_used=invitation.used_at is not None,
        is_expired=_is_expired(invitation.expires_at),
    )


@router.post("/invitations", response_model=InvitationResponse, status_code=status.HTTP_201_CREATED)
async def create_user_invitation(
    data: UserInvitationCreate,
    current_user: User = Depends(get_current_super_admin),  # 招待はサイト管理だけ（#305）。招待の登録は OPEN_REGISTRATION を通らないため
    db: AsyncSession = Depends(get_db)
):
    """Create a normal-user invitation owned by the current user."""
    if data.expires_in_days < 1 or data.expires_in_days > 30:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="有効期限は1日から30日の間で設定してください"
        )

    token = secrets.token_urlsafe(32)
    expires_at = datetime.now(timezone.utc) + timedelta(days=data.expires_in_days)
    invitation = InvitationToken(
        token=token,
        site_role="normal",
        invite_email=str(data.invite_email) if data.invite_email else None,
        created_by=current_user.id,
        expires_at=expires_at
    )

    db.add(invitation)
    await db.commit()
    await db.refresh(invitation)

    return InvitationResponse(
        id=invitation.id,
        token=invitation.token,
        site_role=invitation.site_role,
        invite_email=invitation.invite_email,
        created_by=invitation.created_by,
        expires_at=invitation.expires_at,
        used_at=invitation.used_at,
        used_by=invitation.used_by,
        created_at=invitation.created_at,
        invite_url=_invite_url(invitation.token)
    )


@router.get("/invitations", response_model=List[InvitationListResponse])
async def list_user_invitations(
    skip: int = 0,
    limit: int = 100,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db)
):
    """List invitations created by the current user."""
    result = await db.execute(
        select(InvitationToken)
        .options(selectinload(InvitationToken.creator), selectinload(InvitationToken.used_user))
        .where(InvitationToken.created_by == current_user.id)
        .order_by(InvitationToken.created_at.desc())
        .offset(skip)
        .limit(limit)
    )
    return [_invitation_list_response(invitation) for invitation in result.scalars().all()]


@router.delete("/invitations/{invitation_id}")
async def delete_user_invitation(
    invitation_id: int,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db)
):
    """Delete an unused invitation created by the current user."""
    result = await db.execute(
        select(InvitationToken).where(
            InvitationToken.id == invitation_id,
            InvitationToken.created_by == current_user.id
        )
    )
    invitation = result.scalar_one_or_none()

    if not invitation:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="招待トークンが見つかりません"
        )

    if invitation.used_at:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="既に使用された招待トークンは削除できません"
        )

    await db.delete(invitation)
    await db.commit()

    return {"message": "招待トークンを削除しました"}


# ==================== Admin Invitation Management (super_admin only) ====================
# cookie認証で保護。created_by にログイン中の super_admin（発行者）を記録する。
# Basic認証の admin.py 側は created_by が固定だったため、発行者を正確に追跡できない問題を解決。

@router.post("/admin/invitations", response_model=InvitationResponse, status_code=status.HTTP_201_CREATED)
async def create_admin_invitation(
    data: AdminInvitationCreate,
    current_user: User = Depends(get_current_super_admin),
    db: AsyncSession = Depends(get_db)
):
    """Super admin creates an invitation with a chosen site_role. The creator is the
    logged-in super admin, so each invitation tracks who issued it."""
    if data.site_role not in ("normal", "super_admin"):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="site_roleは'normal'または'super_admin'でなければなりません"
        )

    if data.expires_in_days < 1 or data.expires_in_days > 30:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="有効期限は1日から30日の間で設定してください"
        )

    token = secrets.token_urlsafe(32)
    expires_at = datetime.now(timezone.utc) + timedelta(days=data.expires_in_days)
    invitation = InvitationToken(
        token=token,
        site_role=data.site_role,
        invite_email=str(data.invite_email) if data.invite_email else None,
        created_by=current_user.id,
        expires_at=expires_at
    )

    db.add(invitation)
    await db.commit()
    await db.refresh(invitation)

    invite_url = _invite_url(invitation.token)

    # URL-only 招待（invite_email なし）はメール送信をスキップ
    expires_str = expires_at.strftime("%Y年%m月%d日 %H:%M")
    if data.invite_email:
        send_invitation_email(
            to=str(data.invite_email),
            invite_url=invite_url,
            site_role=data.site_role,
            expires_at=expires_str
        )

    return InvitationResponse(
        id=invitation.id,
        token=invitation.token,
        site_role=invitation.site_role,
        invite_email=invitation.invite_email,
        created_by=invitation.created_by,
        expires_at=invitation.expires_at,
        used_at=invitation.used_at,
        used_by=invitation.used_by,
        created_at=invitation.created_at,
        invite_url=invite_url
    )


@router.get("/admin/invitations", response_model=List[InvitationListResponse])
async def list_admin_invitations(
    skip: int = 0,
    limit: int = 100,
    current_user: User = Depends(get_current_super_admin),
    db: AsyncSession = Depends(get_db)
):
    """List all invitations (super admin only). Includes creator and registrant emails."""
    result = await db.execute(
        select(InvitationToken)
        .options(selectinload(InvitationToken.creator), selectinload(InvitationToken.used_user))
        .order_by(InvitationToken.created_at.desc())
        .offset(skip)
        .limit(limit)
    )
    return [_invitation_list_response(invitation) for invitation in result.scalars().all()]


@router.delete("/admin/invitations/{invitation_id}")
async def delete_admin_invitation(
    invitation_id: int,
    current_user: User = Depends(get_current_super_admin),
    db: AsyncSession = Depends(get_db)
):
    """Delete any unused invitation (super admin only)."""
    result = await db.execute(
        select(InvitationToken).where(InvitationToken.id == invitation_id)
    )
    invitation = result.scalar_one_or_none()

    if not invitation:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="招待トークンが見つかりません"
        )

    if invitation.used_at:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="既に使用された招待トークンは削除できません"
        )

    await db.delete(invitation)
    await db.commit()

    return {"message": "招待トークンを削除しました"}


@router.get("/invite/validate", response_model=InviteValidateResponse)
async def validate_invitation(
    token: str,
    request: Request,
    db: AsyncSession = Depends(get_db)
):
    """
    Validate an invitation token.
    """
    from app.middleware.rate_limit import check_rate_limit
    await check_rate_limit(request, 10, "invite_validate")

    result = await db.execute(
        select(InvitationToken).where(InvitationToken.token == token)
    )
    invitation = result.scalar_one_or_none()

    if not invitation:
        return InviteValidateResponse(
            valid=False,
            site_role="",
            expires_at=datetime.now(timezone.utc),
            has_email=False,
            message="無効な招待トークンです"
        )

    if invitation.used_at:
        return InviteValidateResponse(
            valid=False,
            site_role="",
            expires_at=invitation.expires_at,
            has_email=False,
            message="この招待トークンは既に使用されています"
        )

    if _is_expired(invitation.expires_at):
        return InviteValidateResponse(
            valid=False,
            site_role="",
            expires_at=invitation.expires_at,
            has_email=False,
            message="この招待トークンは有効期限が切れています"
        )

    if not await _creator_can_grant(db, invitation):
        return InviteValidateResponse(
            valid=False,
            site_role="",
            expires_at=invitation.expires_at,
            has_email=False,
            message=INVITE_CREATOR_GONE
        )

    return InviteValidateResponse(
        valid=True,
        site_role=invitation.site_role,
        expires_at=invitation.expires_at,
        invite_email=_mask_email(invitation.invite_email) if invitation.invite_email else None,
        has_email=invitation.invite_email is not None,
        message=None
    )


async def _creator_can_grant(db: AsyncSession, invitation: InvitationToken) -> bool:
    """サイト管理者の招待は、作った人が今も有効なサイト管理者の時だけ使える（#494）。普通の招待は確かめない。"""
    if invitation.site_role != "super_admin":
        return True
    creator = await db.get(User, invitation.created_by)
    return creator is not None and bool(creator.is_active) and creator.site_role == "super_admin"


@router.post("/invite/register", response_model=AuthResponse, status_code=status.HTTP_201_CREATED)
async def register_with_invitation(
    response: Response,
    data: InviteRegisterRequest,
    request: Request,
    db: AsyncSession = Depends(get_db)
):
    """
    Register a new user using an invitation token.
    The user can choose their own email and password.
    """
    await check_rate_limit(request, settings.REGISTER_RATE_LIMIT_PER_MINUTE, "register")

    if not data.agree_terms:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="利用規約とプライバシーポリシーに同意してください"
        )

    # Validate invitation token
    result = await db.execute(
        select(InvitationToken).where(InvitationToken.token == data.token)
    )
    invitation = result.scalar_one_or_none()

    if not invitation:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="無効な招待トークンです"
        )

    if invitation.used_at:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="この招待トークンは既に使用されています"
        )

    if _is_expired(invitation.expires_at):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="この招待トークンは有効期限が切れています"
        )

    if not await _creator_can_grant(db, invitation):
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=INVITE_CREATOR_GONE)

    # メールアドレスの決定: 招待にメールがあればそれを使用、なければ登録フォームから取得
    if invitation.invite_email:
        user_email = invitation.invite_email
    elif data.email:
        user_email = str(data.email)
    else:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="メールアドレスを入力してください"
        )

    # Check if email is already taken
    existing_user = await get_user_by_email(db, user_email)
    if existing_user:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="このメールアドレスは既に使用されています"
        )

    # Validate password
    if len(data.password) < 8:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="パスワードは8文字以上で入力してください"
        )
    if len(data.password) > 100:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="パスワードは100文字以下で入力してください"
        )

    # 使用済みの印は、まだ使われていないときだけ DB の上で付ける。
    # 同じ招待で同時に登録しても、印を付けられた1件だけが先へ進む（#428）。
    now = datetime.now(timezone.utc)
    claimed = await db.execute(
        update(InvitationToken)
        .where(InvitationToken.id == invitation.id, InvitationToken.used_at.is_(None))
        .values(used_at=now)
        .execution_options(synchronize_session=False)
    )
    if claimed.rowcount != 1:
        await db.rollback()
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="この招待トークンは既に使用されています"
        )

    # Create user with the role specified in the invitation（招待の印と同じ取引で確定する）
    user = await create_user(
        db=db,
        email=user_email,
        password=data.password,
        username=data.username,
        commit=False,
    )

    # Set the site role from invitation
    user.site_role = invitation.site_role
    user.terms_agreed_at = now

    invitation.used_at = now
    invitation.used_by = user.id

    await db.commit()
    await db.refresh(user)

    # Generate auth token and set cookie
    access_token = generate_auth_token(user)
    refresh_token = create_refresh_token(user.id)
    set_auth_cookie(response, access_token)
    set_refresh_cookie(response, refresh_token)

    return AuthResponse(
        access_token=access_token,
        token_type="bearer",
        user=UserResponse.model_validate(user)
    )


# ==================== Password Reset ====================

PASSWORD_RESET_EXPIRE_MINUTES = 15  # 認証コードの有効期限（分）


class ForgotPasswordRequest(BaseModel):
    email: EmailStr


class ResetPasswordRequest(BaseModel):
    email: EmailStr
    code: str
    new_password: str


@router.post("/forgot-password")
async def forgot_password(
    data: ForgotPasswordRequest,
    db: AsyncSession = Depends(get_db)
):
    """
    Request a password reset code.
    Sends a 6-digit verification code to the user's email if the account exists.
    Always returns success to prevent email enumeration.
    """
    user = await get_user_by_email(db, data.email)

    if user and not user.is_guest:  # ゲスト（#389）にはメールを送らない
        # Invalidate any existing reset tokens for this user
        result = await db.execute(
            select(PasswordResetToken).where(
                PasswordResetToken.user_id == user.id,
                PasswordResetToken.used_at.is_(None)
            )
        )
        existing_tokens = result.scalars().all()
        for token in existing_tokens:
            token.used_at = datetime.now(timezone.utc)

        # Create new reset token
        reset_token = PasswordResetToken(
            token=PasswordResetToken.generate_token(),
            user_id=user.id,
            expires_at=datetime.now(timezone.utc) + timedelta(minutes=PASSWORD_RESET_EXPIRE_MINUTES)
        )
        db.add(reset_token)
        await db.commit()

        # Send email
        import logging
        logger = logging.getLogger(__name__)
        email_sent = send_password_reset_email(
            to=user.email,
            reset_code=reset_token.token,
            expires_minutes=PASSWORD_RESET_EXPIRE_MINUTES
        )
        if not email_sent:
            logger.error(f"Failed to send password reset email to {user.email}")

    # Always return success to prevent email enumeration
    return {
        "message": "パスワードリセット用の認証コードを送信しました（メールアドレスが登録されている場合）"
    }


@router.post("/reset-password")
async def reset_password(
    response: Response,
    data: ResetPasswordRequest,
    db: AsyncSession = Depends(get_db)
):
    """
    Reset password using the verification code.
    """
    # 6桁コードは総当たり可能な空間のため、コード検証の失敗回数を
    # トークンごとに数え、上限で失効させる（IP レート制限の補完）
    MAX_RESET_CODE_ATTEMPTS = 5

    # Find user by email
    user = await get_user_by_email(db, data.email)
    if not user:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="無効な認証コードです"
        )

    # Find the user's active reset token (forgot-password keeps at most one alive)
    result = await db.execute(
        select(PasswordResetToken).where(
            PasswordResetToken.user_id == user.id,
            PasswordResetToken.used_at.is_(None)
        ).order_by(PasswordResetToken.created_at.desc())
    )
    reset_token = result.scalars().first()

    if not reset_token:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="無効な認証コードです"
        )

    if reset_token.is_expired:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="認証コードの有効期限が切れています"
        )

    if reset_token.failed_attempts >= MAX_RESET_CODE_ATTEMPTS:
        # 上限到達済み: トークンを失効させて総当たりを封じる
        reset_token.used_at = datetime.now(timezone.utc)
        await db.commit()
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="認証コードの試行回数が上限に達しました。もう一度リセットを申し込んでください"
        )

    if not hmac.compare_digest(reset_token.token.encode(), (data.code or "").encode()):
        # 不正コード: 失敗を DB の上で 1 つ足し、返った数で決める（同時に送っても数え漏れない、#428）
        tries = (await db.execute(
            update(PasswordResetToken).where(PasswordResetToken.id == reset_token.id)
            .values(failed_attempts=PasswordResetToken.failed_attempts + 1)
            .returning(PasswordResetToken.failed_attempts)
            .execution_options(synchronize_session=False)
        )).scalar_one()
        if tries >= MAX_RESET_CODE_ATTEMPTS:
            await db.execute(update(PasswordResetToken).where(PasswordResetToken.id == reset_token.id)
                             .values(used_at=datetime.now(timezone.utc)).execution_options(synchronize_session=False))
            await db.commit()
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="認証コードの試行回数が上限に達しました。もう一度リセットを申し込んでください"
            )
        await db.commit()
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="無効な認証コードです"
        )

    # Validate new password
    if len(data.new_password) < 8:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="パスワードは8文字以上で入力してください"
        )
    if len(data.new_password) > 100:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="パスワードは100文字以下で入力してください"
        )

    # Update password（再設定はパスワードを有効に戻す道でもある、2026-11-24）
    user.password_hash = hash_password(data.new_password)
    user.password_disabled = False
    user.failed_login_attempts = 0
    user.locked_until = None

    # Mark token as used: まだ使っておらず、回数の上限に届いていない時だけ（同時に送った分を通さない、#428）
    claimed = await db.execute(
        update(PasswordResetToken).where(
            PasswordResetToken.id == reset_token.id,
            PasswordResetToken.used_at.is_(None),
            PasswordResetToken.failed_attempts < MAX_RESET_CODE_ATTEMPTS,
        ).values(used_at=datetime.now(timezone.utc)).execution_options(synchronize_session=False)
    )
    if claimed.rowcount != 1:
        await db.rollback()
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="認証コードの試行回数が上限に達しました。もう一度リセットを申し込んでください"
        )

    await db.commit()
    await db.refresh(user)

    # Generate auth token and set cookie (auto-login)
    access_token = generate_auth_token(user)
    refresh_token = create_refresh_token(user.id)
    set_auth_cookie(response, access_token)
    set_refresh_cookie(response, refresh_token)

    return AuthResponse(
        access_token=access_token,
        token_type="bearer",
        user=UserResponse.model_validate(user)
    )
