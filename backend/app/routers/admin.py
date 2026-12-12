"""
Site admin router for user management and system administration.

main.py がこのルーターを /api/auth/admin に super_admin（cookie認証）必須で
マウントする。招待APIは auth.py（/api/auth/admin/invitations）を参照。
"""
from datetime import date, timedelta

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, func
from sqlalchemy.orm import selectinload
from typing import List, Optional
from pydantic import BaseModel

from app.database import get_db
from app.models.user import User
from app.models.project import Project
from app.models.invitation import InvitationToken
from app.schemas.user import UserResponse, UserCreate
from app.services.auth import create_user, get_user_by_id
from app.utils.security import hash_password


router = APIRouter()


@router.get("/users", response_model=List[UserResponse])
async def list_users(
    skip: int = 0,
    limit: int = 100,
    db: AsyncSession = Depends(get_db)
):
    """
    List all users. ログインなしの端末の持ち主（ゲスト、#389）はアカウントではないので並べない。
    """
    from sqlalchemy.orm import selectinload
    from app.models.file import File as FileModel
    result = await db.execute(
        select(User).options(selectinload(User.uploaded_files)).where(User.is_guest.is_(False))
        .offset(skip).limit(limit).order_by(User.created_at.desc())
    )
    users = result.scalars().all()
    from app.services.entitlements import quota_for, tiers_of
    tiers = await tiers_of(db, [u.id for u in users])
    responses = []
    for user in users:
        user_dict = {
            "id": user.id,
            "email": user.email,
            "username": user.username,
            "site_role": user.site_role,
            "is_active": user.is_active,
            "storage_quota_bytes": user.storage_quota_bytes,
            "quota_bytes": quota_for(user.storage_quota_bytes, tiers[user.id]),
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
    from app.services.entitlements import effective_quota
    user_dict = {
        "id": user.id,
        "email": user.email,
        "username": user.username,
        "site_role": user.site_role,
        "is_active": user.is_active,
        "storage_quota_bytes": user.storage_quota_bytes,
        "quota_bytes": await effective_quota(db, user),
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
    関連データ: イベント（配下のガチャ・ファイル・ターゲット等含む）、招待トークン
    """
    from app.models.file import File as FileModel
    from app.models.project import Project
    from app.models.gacha import GachaSet, GachaPrize, GachaRoll, GachaDraw, GachaDrawItem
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

    # ユーザーが所有するイベントIDを取得
    proj_result = await db.execute(
        select(Project.id).where(Project.created_by == user_id)
    )
    project_ids = [row[0] for row in proj_result.fetchall()]

    if project_ids:
        # イベント配下のガチャセットIDを取得
        gs_result = await db.execute(
            select(GachaSet.id).where(GachaSet.project_id.in_(project_ids))
        )
        gacha_set_ids = [row[0] for row in gs_result.fetchall()]

        if gacha_set_ids:
            from app.models.gacha import GachaDrawLog
            await db.execute(sa_delete(GachaDrawLog).where(GachaDrawLog.project_id.in_(project_ids)))
            await db.execute(sa_delete(GachaRoll).where(GachaRoll.gacha_set_id.in_(gacha_set_ids)))
            await db.execute(sa_delete(GachaDrawItem).where(GachaDrawItem.gacha_set_id.in_(gacha_set_ids)))
            await db.execute(sa_delete(GachaDraw).where(GachaDraw.gacha_set_id.in_(gacha_set_ids)))
            await db.execute(sa_delete(GachaPrize).where(GachaPrize.gacha_set_id.in_(gacha_set_ids)))
            # レアリティはガチャごと（2026-11-27）でガチャを指すので、ガチャより先に消す
            await db.execute(sa_delete(PrizeTag).where(PrizeTag.project_id.in_(project_ids)))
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

    # 他ユーザーのイベントにアップロードしたファイルも削除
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

    # ON DELETE の無い外部キーでこの利用者を指す行を外す。残すと PostgreSQL で消せず 500 になる（#492）
    from sqlalchemy import update as sa_update
    from app.models.password_reset import PasswordResetToken
    from app.models.listener import Listener
    from app.models.gacha import GachaDraw as _Draw, GachaDrawLog as _DrawLog
    await db.execute(sa_update(InvitationToken).where(InvitationToken.used_by == user_id).values(used_by=None))
    await db.execute(sa_delete(PasswordResetToken).where(PasswordResetToken.user_id == user_id))
    listener_ids = select(Listener.id).where(Listener.owner_id == user_id)
    await db.execute(sa_update(Target).where(Target.listener_id.in_(listener_ids)).values(listener_id=None))
    await db.execute(sa_delete(Listener).where(Listener.owner_id == user_id))
    # ほかの人のイベントでこの人が取り消した回・直した記録は残し、誰がしたかだけ空にする
    await db.execute(sa_update(_Draw).where(_Draw.voided_by == user_id).values(voided_by=None))
    await db.execute(sa_update(_DrawLog).where(_DrawLog.user_id == user_id).values(user_id=None))

    # 作り直した人に招待の特典を付けないため、メールと外部ログインをハッシュで残す（2026-11-24）
    from app.services.referrals import record_deletion
    await record_deletion(db, user)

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
    # 前のパスワードで入ったログインを切る（#426）
    user.token_version = (user.token_version or 0) + 1
    await db.commit()

    return {"message": "パスワードを変更しました"}


@router.get("/stats")
async def get_stats(
    db: AsyncSession = Depends(get_db)
):
    """
    Get system statistics. ゲスト（#389）とその持ち物は数えない。
    """
    account = User.is_guest.is_(False)
    # Count users
    user_count = await db.scalar(select(func.count(User.id)).where(account))
    
    # Count active users
    active_user_count = await db.scalar(
        select(func.count(User.id)).where(account, User.is_active == True)
    )
    
    # Count super admins
    admin_count = await db.scalar(
        select(func.count(User.id)).where(account, User.site_role == "super_admin")
    )
    
    # Count projects
    project_count = await db.scalar(select(func.count(Project.id)).join(User, User.id == Project.created_by).where(account))
    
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


@router.get("/stats/usage")
async def get_usage_stats(
    start: Optional[date] = Query(None, alias="from"),
    end: Optional[date] = Query(None, alias="to"),
    db: AsyncSession = Depends(get_db),
):
    """利用状況（#379）。既定は今日までの 30 日。"""
    from app.services import site_usage
    # 日付の端（0001 年・9999 年）は時差の計算で溢れるので、ありえる範囲だけ受ける
    lo, hi = date(2000, 1, 1), site_usage.today() + timedelta(days=1)
    end = end or site_usage.today()
    if not lo <= end <= hi:
        raise HTTPException(status_code=422, detail="期間を確かめてください")
    start = start or end - timedelta(days=29)
    if not lo <= start <= end:
        raise HTTPException(status_code=422, detail="期間を確かめてください")
    return await site_usage.usage(db, start, end)


# --- ログインなしの預かり分（#417）: main.py が super_admin 以外には 404 で付ける ---
guest_router = APIRouter()


@guest_router.get("/guest-links")
async def list_guest_links(
    page: int = Query(1, ge=1),
    page_size: int = Query(50, ge=1, le=100),
    db: AsyncSession = Depends(get_db),
):
    from app.services import guest_links
    return await guest_links.held_page(db, page, page_size)


@guest_router.post("/guest-links/{target_id}/disable")
async def disable_guest_link(target_id: int, db: AsyncSession = Depends(get_db)):
    from app.services import guest_links
    row = await guest_links.stop(db, target_id)
    if row is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="リンクが見つかりません")
    return row


# --- Discord の Bot の設定（2026-11-22）: 値は入れるだけ。応答は「入っているか」だけで、値は返さない ---
class DiscordSecretsIn(BaseModel):
    """空でない文字列は入れ替える。clear に挙げた鍵は画面の値を消して環境変数に戻す。書かない鍵はそのまま。"""
    discord_bot_token: Optional[str] = None
    discord_client_id: Optional[str] = None
    discord_client_secret: Optional[str] = None
    clear: List[str] = []


@router.get("/discord")
async def get_discord_secrets():
    from app.services import site_secrets
    from app.discord_gateway import read_status
    return site_secrets.status() | {"gateway": await read_status()}


@router.put("/discord")
async def put_discord_secrets(body: DiscordSecretsIn, db: AsyncSession = Depends(get_db)):
    from app.services import site_secrets
    values: dict = {}
    for k in site_secrets.KEYS:
        v = getattr(body, k)
        if isinstance(v, str) and v.strip():
            values[k] = v.strip()
    for k in body.clear:
        if k not in site_secrets.KEYS:
            raise HTTPException(status_code=422, detail="消せない項目です")
        values.setdefault(k, None)
    await site_secrets.save(db, values)
    from app.discord_gateway import read_status
    return site_secrets.status() | {"gateway": await read_status()}
