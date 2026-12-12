"""アカウントの追加の操作: メールアドレスの確認（2026-11-24 設計案 v13）。

BILLING_ENABLED が false の設置では 404（今と同じ）。確かめていない人も今まで通り全部使える（k11）。
"""
from typing import Annotated, Optional

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, Request, status
from fastapi.concurrency import run_in_threadpool
from pydantic import AnyUrl, BaseModel, ConfigDict, Field, UrlConstraints, field_validator
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import settings
from app.database import get_db
from app.middleware.rate_limit import check_rate_limit
from app.models.user import User
from app.routers.auth import get_current_user
from app.services import email_verify, hooks
from app.services.email import send_verify_email
from app.services.entitlements import billing_enabled
from app.services.file_upload import get_file_by_id
from app.services.profile import ICON_MAX_BYTES, render_icon

router = APIRouter()


def require_billing() -> None:
    if not billing_enabled():
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Not Found")


class VerifyCode(BaseModel):
    code: str


@router.post("/auth/verify-email/send")
async def verify_email_send(request: Request, background_tasks: BackgroundTasks,
                            user: User = Depends(get_current_user), db: AsyncSession = Depends(get_db)):
    require_billing()
    await check_rate_limit(request, 3, "verify_email_send")  # 再設定と同じ 1 分 3 回
    if user.email_verified_at is not None:
        return {"verified": True, "sent": False}
    code = await email_verify.issue(db, user.id, user.email)
    # SMTP 送信は応答の後で行い、応答とイベントループを SMTP に待たせない
    background_tasks.add_task(send_verify_email, user.email, code, settings.EMAIL_VERIFY_EXPIRE_MINUTES)
    return {"verified": False, "sent": True}


@router.post("/auth/verify-email")
async def verify_email(request: Request, data: VerifyCode, user: User = Depends(get_current_user),
                       db: AsyncSession = Depends(get_db)):
    require_billing()
    await check_rate_limit(request, 5, "verify_email")  # 再設定と同じ 1 分 5 回
    if user.email_verified_at is not None:
        return {"verified": True, "granted": []}
    try:
        await email_verify.check(db, user.id, data.code)
    except email_verify.VerifyError as e:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=e.message)
    first = await email_verify.mark_verified(db, user)
    granted = await hooks.on_email_verified(db, user) if first else []
    return {"verified": True, "granted": granted}


# ==================== 招待コードとチケット ====================

from app.middleware.rate_limit import _get_client_ip  # noqa: E402
from app.services import referrals  # noqa: E402


class InviteCodeIn(BaseModel):
    code: str


async def _code_payload(db, user):
    row = await referrals.my_code(db, user)
    used = await referrals.used_count(db, user.id)
    got = await referrals.received(db, user)
    return {
        "code": referrals.display(row.code),
        "link": f"{(settings.OAUTH_REDIRECT_BASE or settings.FRONTEND_URL).rstrip('/')}/signup?invite={row.code}",
        "used": used,
        "max_uses": settings.INVITE_CODE_MAX_USES,
        "received": got is not None,
        "received_status": got.status if got else None,
        "email_verified": user.email_verified_at is not None,
    }


@router.get("/me/invite-code")
async def get_invite_code(user: User = Depends(get_current_user), db: AsyncSession = Depends(get_db)):
    require_billing()
    return await _code_payload(db, user)


@router.post("/me/invite-code/regenerate")
async def regenerate_invite_code(user: User = Depends(get_current_user), db: AsyncSession = Depends(get_db)):
    require_billing()
    await referrals.regenerate(db, user)
    return await _code_payload(db, user)


@router.post("/me/invite-code")
async def apply_invite_code(request: Request, data: InviteCodeIn, user: User = Depends(get_current_user),
                            db: AsyncSession = Depends(get_db)):
    require_billing()
    ip = _get_client_ip(request)
    if await referrals.fail_limited(user.id, ip):
        raise HTTPException(status_code=status.HTTP_429_TOO_MANY_REQUESTS,
                            detail="試行回数が上限に達しました。しばらく待ってから再度お試しください",
                            headers={"Retry-After": "3600"})
    uid, verified = user.id, user.email_verified_at is not None
    r = await referrals.register(db, user, data.code)
    if r["status"] in (referrals.NOT_FOUND, referrals.REVOKED):
        await referrals.record_fail(uid, ip)
    return {**r, "email_verified": verified}


def _ticket_out(t):
    return {"id": t.id, "granted_at": t.granted_at.isoformat() if t.granted_at else None,
            "used_at": t.used_at.isoformat() if t.used_at else None}


@router.get("/me/tickets")
async def list_tickets(user: User = Depends(get_current_user), db: AsyncSession = Depends(get_db)):
    require_billing()
    ts = await referrals.tickets(db, user)
    return {"tickets": [_ticket_out(t) for t in ts], "unused": sum(1 for t in ts if t.used_at is None),
            "days": settings.INVITE_TICKET_DAYS}


class TicketUse(BaseModel):
    id: int | None = None


@router.post("/me/tickets/use")
async def use_ticket(data: TicketUse, user: User = Depends(get_current_user), db: AsyncSession = Depends(get_db)):
    require_billing()
    r = await referrals.use_ticket(db, user, data.id)
    if r.get("reason") == "extend_failed":
        raise HTTPException(status_code=status.HTTP_502_BAD_GATEWAY,
                            detail="次回の請求日を変更できませんでした。チケットは使用していません。しばらく待ってから再度お試しください")
    if not r["used"]:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="使用できるチケットがありません")
    return r



# ==================== 参加者と配信者の切り替え（2026-11-24 段 6） ====================
# 画面の見せ方だけ。配信者の API はどちらでも今まで通り呼べる。NULL の既存の人は配信者のまま＝今と同じ。

class ModeIn(BaseModel):
    mode: str


@router.put("/me/mode")
async def set_mode(data: ModeIn, user: User = Depends(get_current_user), db: AsyncSession = Depends(get_db)):
    if data.mode not in ("streamer", "viewer"):
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail="streamer か viewer")
    user.last_mode = data.mode
    await db.commit()
    return {"mode": user.last_mode}


# ==================== ユーザー名（2026-11-25 設定の画面） ====================
# 作成の時の欄と同じ users.username。受け取りページなどの配信者名もここから出る。空白は打ったまま残す。

class UsernameIn(BaseModel):
    username: str


@router.put("/me/username")
async def set_username(data: UsernameIn, user: User = Depends(get_current_user), db: AsyncSession = Depends(get_db)):
    name = data.username
    if not name.strip():
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="ユーザー名を入力してください")
    if len(name) > 100:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="ユーザー名は100文字以下で入力してください")
    user.username = name
    await db.commit()
    return {"username": user.username}


# ==================== 受け取りページの配信者欄（#390） ====================
# 自分の分だけを読み書きする（課金に依存しない）。PUT は丸ごと置き換え。

class ProfileLink(BaseModel):
    url: Annotated[AnyUrl, UrlConstraints(allowed_schemes=["http", "https"], host_required=True)]

    @field_validator("url")
    @classmethod
    def _stored_length(cls, v):
        # 日本語は %XX に伸びる。保存する形で数えないと、読み出した値を保存し直せない
        if len(str(v)) > 500:
            raise ValueError("リンクが長すぎます")
        return v


class ProfileIn(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)

    handle: Optional[str] = Field(None, max_length=50)
    bio: Optional[str] = Field(None, max_length=160)
    links: list[ProfileLink] = Field(default_factory=list, max_length=3)
    icon_file_id: Optional[int] = None
    show_next: bool = False


def _profile_out(user: User) -> dict:
    return {"handle": user.profile_handle, "bio": user.profile_bio, "links": user.profile_links or [],
            "icon_file_id": user.profile_icon_file_id, "show_next": user.profile_show_next}


@router.get("/me/profile")
async def get_profile(user: User = Depends(get_current_user)):
    return _profile_out(user)


async def _check_icon(db: AsyncSession, user: User, file_id: int) -> None:
    f = await get_file_by_id(db, file_id, owner_id=user.id)
    if f is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="ファイルが見つかりません")
    if f.file_type != "file" or f.file_size > ICON_MAX_BYTES:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail="アイコンには 10MB までの画像を選んでください")
    try:
        await run_in_threadpool(render_icon, f.file_path)
    except ValueError as e:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail=str(e))


@router.put("/me/profile")
async def put_profile(data: ProfileIn, user: User = Depends(get_current_user), db: AsyncSession = Depends(get_db)):
    if data.icon_file_id is not None and data.icon_file_id != user.profile_icon_file_id:
        await _check_icon(db, user, data.icon_file_id)
    user.profile_handle = data.handle or None
    user.profile_bio = data.bio or None
    user.profile_links = [{"url": str(x.url)} for x in data.links] or None
    user.profile_icon_file_id = data.icon_file_id
    user.profile_show_next = data.show_next
    await db.commit()
    return _profile_out(user)
