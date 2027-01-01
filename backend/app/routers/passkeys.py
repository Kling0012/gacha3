"""パスキー（WebAuthn、2026-11-24 設計案 v13）。WEBAUTHN_RP_ID が空の設置では全部 404。

- 登録は作成済みのアカウントにセキュリティのページから追加する。追加した時、パスワードを持つ人にだけ
  「パスワードを無効にするか」を画面で聞く（DELETE /api/auth/password）。無効にした人はパスワードのログインを断り、
  メールの再設定で戻れる（端末をなくした時の道）。
- challenge は 5 分・1 回きり（services/onetime）。
"""
from datetime import datetime, timezone
from typing import Any, Optional

from fastapi import APIRouter, Depends, HTTPException, Request, Response, status
from pydantic import BaseModel, Field
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import settings
from app.database import get_db
from app.middleware.rate_limit import check_rate_limit
from app.models.billing import AuthIdentity, WebAuthnCredential
from app.models.user import User
from app.routers.auth import get_current_user, set_auth_cookie, set_refresh_cookie
from app.schemas.user import AuthResponse, UserResponse
from app.services import onetime
from app.services.auth import generate_auth_token
from app.utils.security import create_refresh_token

router = APIRouter()


def _need() -> None:
    if not settings.WEBAUTHN_RP_ID:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Not Found")


def _origins() -> list[str]:
    return [o.strip() for o in settings.WEBAUTHN_ORIGINS.split(",") if o.strip()] or [settings.FRONTEND_URL]


def _wa():
    import webauthn
    from webauthn.helpers import base64url_to_bytes, bytes_to_base64url, options_to_json
    from webauthn.helpers.structs import (AuthenticatorSelectionCriteria, PublicKeyCredentialDescriptor,
                                          ResidentKeyRequirement, UserVerificationRequirement)
    return webauthn, base64url_to_bytes, bytes_to_base64url, options_to_json, AuthenticatorSelectionCriteria, \
        PublicKeyCredentialDescriptor, ResidentKeyRequirement, UserVerificationRequirement


async def _creds(db: AsyncSession, user_id: int) -> list[WebAuthnCredential]:
    return list((await db.execute(select(WebAuthnCredential).where(WebAuthnCredential.user_id == user_id)
                                  .order_by(WebAuthnCredential.id))).scalars())


def _out(c: WebAuthnCredential) -> dict:
    return {"id": c.id, "name": c.name, "created_at": c.created_at.isoformat() if c.created_at else None,
            "last_used_at": c.last_used_at.isoformat() if c.last_used_at else None}


async def _external_only(db: AsyncSession, user: User) -> bool:
    """外部ログインで始めた人（パスワードを持たない）。"""
    has_ident = bool(await db.scalar(select(func.count(AuthIdentity.id)).where(AuthIdentity.user_id == user.id)))
    return has_ident and (user.password_hash or "").startswith("!")


async def security_state(db: AsyncSession, user: User) -> dict:
    has_password = not (user.password_hash or "").startswith("!")
    return {
        "has_password": has_password,
        "password_disabled": bool(user.password_disabled),
        "passkeys": [_out(c) for c in await _creds(db, user.id)],
    }


@router.get("/passkeys")
async def list_passkeys(user: User = Depends(get_current_user), db: AsyncSession = Depends(get_db)):
    _need()
    return await security_state(db, user)


@router.post("/passkey/register/options")
async def register_options(user: User = Depends(get_current_user), db: AsyncSession = Depends(get_db)):
    _need()
    webauthn, b2b, b64, to_json, Sel, Desc, RK, UV = _wa()
    opts = webauthn.generate_registration_options(
        rp_id=settings.WEBAUTHN_RP_ID, rp_name=settings.WEBAUTHN_RP_NAME,
        user_id=str(user.id).encode(), user_name=user.email, user_display_name=user.username or user.email,
        exclude_credentials=[Desc(id=b2b(c.credential_id)) for c in await _creds(db, user.id)],
        authenticator_selection=Sel(resident_key=RK.PREFERRED, user_verification=UV.PREFERRED),
    )
    state = await onetime.put("pk-reg", {"u": user.id, "c": b64(opts.challenge)})
    import json
    return {"state": state, "options": json.loads(to_json(opts))}


class RegisterVerify(BaseModel):
    state: str = Field(..., max_length=100)
    credential: dict[str, Any]
    name: Optional[str] = Field(None, max_length=100)


@router.post("/passkey/register/verify")
async def register_verify(data: RegisterVerify, user: User = Depends(get_current_user), db: AsyncSession = Depends(get_db)):
    _need()
    st = await onetime.take("pk-reg", data.state)
    if not st or st.get("u") != user.id:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="確認の期限が切れました。もう一度お試しください")
    webauthn, b2b, b64, *_ = _wa()
    try:
        v = webauthn.verify_registration_response(credential=data.credential, expected_challenge=b2b(st["c"]),
                                                  expected_rp_id=settings.WEBAUTHN_RP_ID, expected_origin=_origins())
    except Exception:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="パスキーを確認できませんでした")
    cid = b64(v.credential_id)
    if await db.scalar(select(WebAuthnCredential.id).where(WebAuthnCredential.credential_id == cid)):
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="このパスキーは登録済みです")
    n = len(await _creds(db, user.id))
    transports = (data.credential.get("response") or {}).get("transports")
    db.add(WebAuthnCredential(user_id=user.id, credential_id=cid, public_key=v.credential_public_key,
                              sign_count=v.sign_count, transports=transports if isinstance(transports, list) else None,
                              name=(data.name or "").strip() or f"パスキー {n + 1}"))
    await db.commit()
    s = await security_state(db, user)
    # パスワードを持つ人にだけ、その場で無効にするかを聞く
    return {**s, "ask_disable_password": s["has_password"] and not s["password_disabled"]}


class Rename(BaseModel):
    name: str = Field(..., min_length=1, max_length=100)


@router.patch("/passkeys/{pid}")
async def rename_passkey(pid: int, data: Rename, user: User = Depends(get_current_user), db: AsyncSession = Depends(get_db)):
    _need()
    c = await db.get(WebAuthnCredential, pid)
    if c is None or c.user_id != user.id:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="パスキーが見つかりません")
    c.name = data.name.strip()
    await db.commit()
    return await security_state(db, user)


@router.delete("/passkeys/{pid}")
async def delete_passkey(pid: int, user: User = Depends(get_current_user), db: AsyncSession = Depends(get_db)):
    _need()
    c = await db.get(WebAuthnCredential, pid)
    if c is None or c.user_id != user.id:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="パスキーが見つかりません")
    others = [x for x in await _creds(db, user.id) if x.id != pid]
    # ログインの手段が無くなる削除は断る（パスワードを無効にしていて、外部ログインも無い人の最後の 1 つ）
    ident = bool(await db.scalar(select(func.count(AuthIdentity.id)).where(AuthIdentity.user_id == user.id)))
    if not others and user.password_disabled and not ident:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST,
                            detail="最後のパスキーは削除できません。先にパスワードを有効にしてください")
    await db.delete(c)
    await db.commit()
    return await security_state(db, user)


@router.delete("/password")
async def disable_password(response: Response, user: User = Depends(get_current_user),
                           db: AsyncSession = Depends(get_db)):
    """パスワードを無効にする（パスキーがある時だけ）。メールの再設定で有効に戻る。"""
    _need()
    if not await _creds(db, user.id):
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="パスキーを追加してから無効にしてください")
    user.password_disabled = True
    # 前の access/refresh token を使えなくする（#426）。この画面の人は新しい版でログインしたままにする
    user.token_version = (getattr(user, "token_version", 0) or 0) + 1
    await db.commit()
    set_auth_cookie(response, generate_auth_token(user))
    set_refresh_cookie(response, create_refresh_token(user.id, getattr(user, "token_version", 0)))
    return await security_state(db, user)


@router.post("/password/enable")
async def enable_password(user: User = Depends(get_current_user), db: AsyncSession = Depends(get_db)):
    _need()
    user.password_disabled = False
    await db.commit()
    return await security_state(db, user)


@router.post("/passkey/login/options")
async def login_options(request: Request):
    _need()
    await check_rate_limit(request, settings.LOGIN_RATE_LIMIT_PER_MINUTE, "passkey_login")
    webauthn, b2b, b64, to_json, Sel, Desc, RK, UV = _wa()
    opts = webauthn.generate_authentication_options(rp_id=settings.WEBAUTHN_RP_ID, user_verification=UV.PREFERRED)
    state = await onetime.put("pk-login", {"c": b64(opts.challenge)})
    import json
    return {"state": state, "options": json.loads(to_json(opts))}


class LoginVerify(BaseModel):
    state: str = Field(..., max_length=100)
    credential: dict[str, Any]


@router.post("/passkey/login/verify", response_model=AuthResponse)
async def login_verify(request: Request, response: Response, data: LoginVerify, db: AsyncSession = Depends(get_db)):
    _need()
    await check_rate_limit(request, settings.LOGIN_RATE_LIMIT_PER_MINUTE, "passkey_login")
    st = await onetime.take("pk-login", data.state)
    bad = HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="パスキーでログインできませんでした")
    if not st:
        raise bad
    webauthn, b2b, b64, *_ = _wa()
    cid = str(data.credential.get("rawId") or data.credential.get("id") or "")
    c = (await db.execute(select(WebAuthnCredential).where(WebAuthnCredential.credential_id == cid))).scalars().first()
    if c is None:
        raise bad
    try:
        v = webauthn.verify_authentication_response(
            credential=data.credential, expected_challenge=b2b(st["c"]), expected_rp_id=settings.WEBAUTHN_RP_ID,
            expected_origin=_origins(), credential_public_key=c.public_key, credential_current_sign_count=c.sign_count)
    except Exception:
        raise bad
    user = await db.get(User, c.user_id)
    if user is None or not user.is_active:
        raise bad
    c.sign_count = v.new_sign_count
    c.last_used_at = datetime.now(timezone.utc)
    await db.commit()
    await db.refresh(user)
    access = generate_auth_token(user)
    set_auth_cookie(response, access)
    set_refresh_cookie(response, create_refresh_token(user.id, getattr(user, "token_version", 0)))
    return AuthResponse(access_token=access, token_type="bearer", user=UserResponse.model_validate(user))
