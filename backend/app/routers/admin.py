"""
Site admin router for user management and system administration.
このルーターはadmin_main.pyでBasic認証によって保護されます。
"""
from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, func
from sqlalchemy.orm import selectinload
from typing import List, Optional
from pydantic import BaseModel, EmailStr
from datetime import datetime, timezone, timedelta
import secrets

from app.database import get_db
from app.models.user import User
from app.models.project import Project
from app.models.invitation import InvitationToken
from app.schemas.user import UserResponse, UserCreate
from app.services.auth import create_user, get_user_by_id
from app.utils.security import hash_password
from app.services.email import send_invitation_email


router = APIRouter()


@router.get("/users", response_model=List[UserResponse])
async def list_users(
    skip: int = 0,
    limit: int = 100,
    db: AsyncSession = Depends(get_db)
):
    """
    List all users.
    """
    from sqlalchemy.orm import selectinload
    from app.models.file import File as FileModel
    result = await db.execute(
        select(User).options(selectinload(User.uploaded_files)).offset(skip).limit(limit).order_by(User.created_at.desc())
    )
    users = result.scalars().all()
    responses = []
    for user in users:
        user_dict = {
            "id": user.id,
            "email": user.email,
            "username": user.username,
            "site_role": user.site_role,
            "is_active": user.is_active,
            "storage_quota_bytes": user.storage_quota_bytes,
            "file_expiry_days": user.file_expiry_days,
            "total_upload_bytes": sum(f.file_size for f in user.uploaded_files),
            "created_at": user.created_at,
        }
        responses.append(UserResponse.model_validate(user_dict))
    return responses


@router.get("/users/{user_id}", response_model=UserResponse)
async def get_user(
    user_id: int,
    db: AsyncSession = Depends(get_db)
):
    """
    Get a specific user by ID.
    """
    from sqlalchemy.orm import selectinload
    result = await db.execute(
        select(User).options(selectinload(User.uploaded_files)).where(User.id == user_id)
    )
    user = result.scalar_one_or_none()
    if not user:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="ユーザーが見つかりません"
        )
    user_dict = {
        "id": user.id,
        "email": user.email,
        "username": user.username,
        "site_role": user.site_role,
        "is_active": user.is_active,
        "storage_quota_bytes": user.storage_quota_bytes,
        "file_expiry_days": user.file_expiry_days,
        "total_upload_bytes": sum(f.file_size for f in user.uploaded_files),
        "created_at": user.created_at,
    }
    return UserResponse.model_validate(user_dict)


@router.post("/users", response_model=UserResponse, status_code=status.HTTP_201_CREATED)
async def create_user_admin(
    user_data: UserCreate,
    site_role: str = "normal",
    db: AsyncSession = Depends(get_db)
):
    """
    Create a new user.
    
    site_role can be "normal" or "super_admin".
    """
    if site_role not in ["normal", "super_admin"]:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="site_roleは'normal'または'super_admin'でなければなりません"
        )
    
    user = await create_user(
        db=db,
        email=user_data.email,
        password=user_data.password,
        username=user_data.username
    )
    
    # Update site_role if specified
    if site_role != "normal":
        user.site_role = site_role
        await db.commit()
        await db.refresh(user)
    
    return UserResponse.model_validate(user)


@router.patch("/users/{user_id}/role")
async def update_user_role(
    user_id: int,
    site_role: str,
    db: AsyncSession = Depends(get_db)
):
    """
    Update a user's site role.
    """
    if site_role not in ["normal", "super_admin"]:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="site_roleは'normal'または'super_admin'でなければなりません"
        )
    
    user = await get_user_by_id(db, user_id)
    if not user:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="ユーザーが見つかりません"
        )
    
    user.site_role = site_role
    await db.commit()
    await db.refresh(user)
    
    return {"message": "ユーザーの権限を更新しました", "user": UserResponse.model_validate(user)}


@router.patch("/users/{user_id}/active")
async def toggle_user_active(
    user_id: int,
    is_active: bool,
    db: AsyncSession = Depends(get_db)
):
    """
    Activate or deactivate a user.
    """
    user = await get_user_by_id(db, user_id)
    if not user:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="ユーザーが見つかりません"
        )
    
    user.is_active = is_active
    await db.commit()
    await db.refresh(user)
    
    return {"message": f"ユーザーを{'有効化' if is_active else '無効化'}しました", "user": UserResponse.model_validate(user)}


@router.delete("/users/{user_id}")
async def delete_user(
    user_id: int,
    db: AsyncSession = Depends(get_db)
):
    """
    ユーザーとその関連データをすべて削除する。
    関連データ: プロジェクト（配下のガチャ・ファイル・ターゲット等含む）、招待トークン
    """
    from app.models.file import File as FileModel
    from app.models.project import Project
    from app.models.gacha import GachaSet, GachaPrize, GachaRoll
    from app.models.distribution import Distribution
    from app.models.target import Target
    from app.models.prize_tag import PrizeTag
    from app.models.invitation import InvitationToken
    from sqlalchemy import delete as sa_delete
    import os

    user = await get_user_by_id(db, user_id)
    if not user:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="ユーザーが見つかりません"
        )

    # ユーザーが所有するプロジェクトIDを取得
    proj_result = await db.execute(
        select(Project.id).where(Project.created_by == user_id)
    )
    project_ids = [row[0] for row in proj_result.fetchall()]

    if project_ids:
        # プロジェクト配下のガチャセットIDを取得
        gs_result = await db.execute(
            select(GachaSet.id).where(GachaSet.project_id.in_(project_ids))
        )
        gacha_set_ids = [row[0] for row in gs_result.fetchall()]

        if gacha_set_ids:
            await db.execute(sa_delete(GachaRoll).where(GachaRoll.gacha_set_id.in_(gacha_set_ids)))
            await db.execute(sa_delete(GachaPrize).where(GachaPrize.gacha_set_id.in_(gacha_set_ids)))
            await db.execute(sa_delete(GachaSet).where(GachaSet.id.in_(gacha_set_ids)))

        await db.execute(sa_delete(Distribution).where(Distribution.project_id.in_(project_ids)))

        # ファイルの実体も削除
        file_result = await db.execute(
            select(FileModel).where(FileModel.project_id.in_(project_ids))
        )
        for f in file_result.scalars().all():
            if f.file_path and os.path.exists(f.file_path):
                try:
                    os.remove(f.file_path)
                except OSError:
                    pass

        await db.execute(sa_delete(FileModel).where(FileModel.project_id.in_(project_ids)))
        await db.execute(sa_delete(Target).where(Target.project_id.in_(project_ids)))
        await db.execute(sa_delete(PrizeTag).where(PrizeTag.project_id.in_(project_ids)))
        await db.execute(sa_delete(Project).where(Project.id.in_(project_ids)))

    # 他ユーザーのプロジェクトにアップロードしたファイルも削除
    other_files_result = await db.execute(
        select(FileModel).where(FileModel.uploaded_by == user_id)
    )
    for f in other_files_result.scalars().all():
        if f.file_path and os.path.exists(f.file_path):
            try:
                os.remove(f.file_path)
            except OSError:
                pass
    await db.execute(sa_delete(FileModel).where(FileModel.uploaded_by == user_id))

    # 招待トークン削除
    await db.execute(sa_delete(InvitationToken).where(InvitationToken.created_by == user_id))

    # ユーザー本体を削除
    await db.delete(user)
    await db.commit()

    return {
        "message": "ユーザーと関連データを削除しました",
        "deleted_projects": len(project_ids),
    }


class StorageSettingsRequest(BaseModel):
    storage_quota_bytes: Optional[int] = None  # Noneを渡すと無制限にリセット
    file_expiry_days: Optional[int] = None      # Noneを渡すと無期限にリセット
    reset_quota: bool = False    # Trueのとき storage_quota_bytesをNULLにリセット
    reset_expiry: bool = False   # Trueのとき file_expiry_daysをNULLにリセット


@router.patch("/users/{user_id}/storage")
async def update_user_storage_settings(
    user_id: int,
    data: StorageSettingsRequest,
    db: AsyncSession = Depends(get_db)
):
    """
    Update storage quota and file expiry settings for a user.
    """
    user = await get_user_by_id(db, user_id)
    if not user:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="ユーザーが見つかりません"
        )

    if data.reset_quota:
        user.storage_quota_bytes = None
    elif data.storage_quota_bytes is not None:
        if data.storage_quota_bytes < 0:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="容量制限は0以上で設定してください"
            )
        user.storage_quota_bytes = data.storage_quota_bytes

    if data.reset_expiry:
        user.file_expiry_days = None
    elif data.file_expiry_days is not None:
        if data.file_expiry_days < 1:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="ファイル有効期限は1日以上で設定してください"
            )
        user.file_expiry_days = data.file_expiry_days

    await db.commit()
    await db.refresh(user)

    return {"message": "ストレージ設定を更新しました"}


class PasswordChangeRequest(BaseModel):
    new_password: str


@router.patch("/users/{user_id}/password")
async def change_user_password(
    user_id: int,
    data: PasswordChangeRequest,
    db: AsyncSession = Depends(get_db)
):
    """
    Change a user's password.
    """
    if len(data.new_password) < 8:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="パスワードは8文字以上で入力してください"
        )

    user = await get_user_by_id(db, user_id)
    if not user:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="ユーザーが見つかりません"
        )

    user.password_hash = hash_password(data.new_password)
    await db.commit()

    return {"message": "パスワードを変更しました"}


# ==================== Invitation APIs ====================

class InvitationCreate(BaseModel):
    invite_email: Optional[EmailStr] = None
    site_role: str = "normal"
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


@router.post("/invitations", response_model=InvitationResponse, status_code=status.HTTP_201_CREATED)
async def create_invitation(
    data: InvitationCreate,
    db: AsyncSession = Depends(get_db)
):
    """
    Create an invitation token.
    """
    # スーパー管理者ユーザーを取得
    from sqlalchemy import select
    result = await db.execute(
        select(User).where(User.site_role == "super_admin").order_by(User.id).limit(1)
    )
    super_admin = result.scalar_one_or_none()
    if not super_admin:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="スーパー管理者ユーザーが見つかりません"
        )
    admin_user_id = super_admin.id
    
    if data.site_role not in ["normal", "super_admin"]:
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
        invite_email=data.invite_email,
        created_by=admin_user_id,
        expires_at=expires_at
    )
    
    db.add(invitation)
    await db.commit()
    await db.refresh(invitation)
    
    # Generate invite URL (frontend URL)
    from app.config import settings
    invite_url = f"{settings.FRONTEND_URL}/invite?token={token}"

    # Send invitation email only when an address is provided.
    # URL-only invitations (no invite_email) skip sending and rely on the
    # registration form to capture the invitee's email instead.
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


@router.get("/invitations", response_model=List[InvitationListResponse])
async def list_invitations(
    skip: int = 0,
    limit: int = 100,
    db: AsyncSession = Depends(get_db)
):
    """
    List all invitations.
    """
    result = await db.execute(
        select(InvitationToken)
        .options(selectinload(InvitationToken.creator), selectinload(InvitationToken.used_user))
        .offset(skip)
        .limit(limit)
        .order_by(InvitationToken.created_at.desc())
    )
    invitations = result.scalars().all()
    
    response = []
    for inv in invitations:
        is_expired = datetime.now(timezone.utc) > inv.expires_at.replace(tzinfo=timezone.utc) if inv.expires_at.tzinfo is None else datetime.now(timezone.utc) > inv.expires_at
        
        response.append(InvitationListResponse(
            id=inv.id,
            token=inv.token,
            site_role=inv.site_role,
            invite_email=inv.invite_email,
            created_by_email=inv.creator.email if inv.creator else "Unknown",
            expires_at=inv.expires_at,
            used_at=inv.used_at,
            used_by_email=inv.used_user.email if inv.used_user else None,
            created_at=inv.created_at,
            is_used=inv.used_at is not None,
            is_expired=is_expired
        ))
    
    return response


@router.delete("/invitations/{invitation_id}")
async def delete_invitation(
    invitation_id: int,
    db: AsyncSession = Depends(get_db)
):
    """
    Delete an unused invitation.
    """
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


@router.get("/stats")
async def get_stats(
    db: AsyncSession = Depends(get_db)
):
    """
    Get system statistics.
    """
    # Count users
    user_count = await db.scalar(select(func.count(User.id)))
    
    # Count active users
    active_user_count = await db.scalar(
        select(func.count(User.id)).where(User.is_active == True)
    )
    
    # Count super admins
    admin_count = await db.scalar(
        select(func.count(User.id)).where(User.site_role == "super_admin")
    )
    
    # Count projects
    project_count = await db.scalar(select(func.count(Project.id)))
    
    return {
        "users": {
            "total": user_count,
            "active": active_user_count,
            "super_admins": admin_count
        },
        "projects": {
            "total": project_count
        }
    }
