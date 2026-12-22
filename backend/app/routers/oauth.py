"""外部ログインの口（2026-11-24 設計案 v13、段 5）。鍵の無い provider は 404。

GET  /api/auth/oauth/{p}/start?mode=login|link&invite=&next=&agree_terms=   提供元へ（302）
GET  /api/auth/oauth/{p}/callback                              提供元から戻る（302 で画面へ）
POST /api/auth/oauth/pending/email {pending, email}             X でメールが返らない人: 確認コードを送る
POST /api/auth/oauth/pending/verify {pending, code, agree_terms} 確かめたらアカウントを作ってログイン
POST /api/auth/oauth/pending/terms {pending, agree_terms}       同意せずに戻った人: 同意したらアカウントを作ってログイン
GET  /api/auth/identities ・ DELETE /api/auth/identities/{p}     セキュリティのページの連携
画面への戻り先は /login?oauth=<理由>・/security?oauth=<理由>・/signup/email?pending=<鍵>・/signup/terms?pending=<鍵>・next。

アカウントを作るのは利用規約・プライバシーポリシーに同意した時だけ（#306、通常の作成と同じ）。作成のページで同意して
押した人は start の agree_terms で持ち越し、そのまま作る。同意せずに戻った人（ログインのページから初めての外部アカウント）は
作らずに /signup/terms へ回し、同意したら作る。作った時に terms_agreed_at を記録する。
"""
import hashlib
import hmac
import secrets
from datetime import datetime, timezone
from typing import Optional
from urllib.parse import quote

from fastapi import APIRouter, Depends, HTTPException, Request, Response, status
from fastapi.responses import RedirectResponse
from pydantic import BaseModel, EmailStr, Field
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import settings
from app.schemas.ui_tour import new_account_tour
from app.database import get_db
from app.middleware.rate_limit import check_rate_limit
from app.models.billing import AuthIdentity
from app.models.user import User
from app.routers.auth import get_current_user, get_current_user_optional, set_auth_cookie, set_refresh_cookie
from app.schemas.user import AuthResponse, UserResponse
from app.services import oauth, onetime
from app.services.auth import generate_auth_token, get_user_by_email
from app.utils.security import create_refresh_token

router = APIRouter()


def _need(p: str) -> None:
    if not oauth.enabled(p):
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Not Found")


def _safe_next(n: Optional[str]) -> str:
    return n if n and n.startswith("/") and not n.startswith("//") else "/p"


OAUTH_STATE_COOKIE_NAME = "oauth_state"
OAUTH_STATE_COOKIE_PATH = "/api/auth/oauth"
OAUTH_STATE_TTL = 600


def _go(path: str) -> RedirectResponse:
    return RedirectResponse(oauth.base() + path, status_code=status.HTTP_302_FOUND)


def _set_state_cookie(resp: Response, nonce: str) -> None:
    resp.set_cookie(
        key=OAUTH_STATE_COOKIE_NAME,
        value=nonce,
        max_age=OAUTH_STATE_TTL,
        httponly=True,
        secure=settings.ENVIRONMENT == "production",
        samesite="lax",
        path=OAUTH_STATE_COOKIE_PATH,
    )


def _clear_state_cookie(resp: Response) -> Response:
    resp.delete_cookie(
        key=OAUTH_STATE_COOKIE_NAME,
        httponly=True,
        secure=settings.ENVIRONMENT == "production",
        samesite="lax",
        path=OAUTH_STATE_COOKIE_PATH,
    )
    return resp


def _cb_go(path: str) -> RedirectResponse:
    return _clear_state_cookie(_go(path))


def _login(resp: Response, user: User) -> None:
    set_auth_cookie(resp, generate_auth_token(user))
    set_refresh_cookie(resp, create_refresh_token(user.id))


TERMS_REQUIRED = "利用規約とプライバシーポリシーに同意してください"


def _no_password() -> str:
    """外部ログインで始めた人のパスワード（照合に使えない値）。"""
    return "!" + secrets.token_urlsafe(24)


async def _create(db: AsyncSession, email: str, verified: bool, name: Optional[str], p: str, subject: str,
                  invite: Optional[str], *, agreed: bool) -> tuple[User, list]:
    """アカウントを作る。招待コードがあれば登録し、確認済みのメールならその場で付いたチケットの id を返す。"""
    if not agreed:  # 同意なしでは作らない（#306）。呼ぶ側で確かめているはずの最後の守り
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=TERMS_REQUIRED)
    now = datetime.now(timezone.utc)
    u = User(email=email, password_hash=_no_password(), username=(name or None) and name[:100], is_active=True,
             storage_quota_bytes=settings.DEFAULT_STORAGE_QUOTA_BYTES,
             email_verified_at=now if verified else None, terms_agreed_at=now,
             ui_tour=new_account_tour())  # 新しいアカウントだけ案内の申し出を出す（#350）
    db.add(u)
    await db.flush()
    db.add(AuthIdentity(user_id=u.id, provider=p, subject=subject, email=email, email_verified=verified))
    await db.commit()
    await db.refresh(u)
    granted: list = []
    if invite and settings.BILLING_ENABLED:
        from app.services import referrals
        try:
            granted = (await referrals.register(db, u, invite))["granted"]
        except Exception:
            pass  # 打ち間違いでも作成は止めない
    return u, granted


def _granted_next(granted: list, nxt: str) -> str:
    """招待のチケットがその場で付いた人は、プランのページで「今すぐ使用」を 1 回出す（2026-11-28 招待の決定）。"""
    return f"/plan?granted={int(granted[0])}" if granted else nxt


@router.get("/oauth/{p}/start")
async def start(p: str, request: Request, mode: str = "login", invite: Optional[str] = None, next: Optional[str] = None,
                agree_terms: bool = False, user: Optional[User] = Depends(get_current_user_optional)):
    _need(p)
    if p == "x" and settings.X_LOGIN_PAUSED:
        return _go("/login?oauth=x_paused")
    await check_rate_limit(request, settings.LOGIN_RATE_LIMIT_PER_MINUTE, "oauth_start")
    if mode == "link" and user is None:
        return _go("/login?oauth=need_login")
    verifier, challenge = oauth.pkce()
    nonce = secrets.token_urlsafe(24)
    state = await onetime.put("oauth", {"p": p, "v": verifier, "m": "link" if mode == "link" else "login",
                                        "u": user.id if (mode == "link" and user) else None,
                                        "i": (invite or "")[:20] or None, "n": _safe_next(next),
                                        "a": bool(agree_terms) and mode != "link", "c": nonce}, ttl=OAUTH_STATE_TTL)
    resp = RedirectResponse(oauth.authorize_url(p, state, challenge), status_code=status.HTTP_302_FOUND)
    _set_state_cookie(resp, nonce)
    return resp


@router.get("/oauth/{p}/callback")
async def callback(p: str, request: Request, code: Optional[str] = None, state: Optional[str] = None,
                   error: Optional[str] = None, user: Optional[User] = Depends(get_current_user_optional),
                   db: AsyncSession = Depends(get_db)):
    _need(p)
    await check_rate_limit(request, settings.LOGIN_RATE_LIMIT_PER_MINUTE, "oauth_callback")
    st = await onetime.take("oauth", state or "")
    if not st or st.get("p") != p:
        return _cb_go("/login?oauth=expired")
    back = "/security" if st["m"] == "link" else "/login"
    cookie_nonce = request.cookies.get(OAUTH_STATE_COOKIE_NAME)
    expected_nonce = st.get("c")
    if not cookie_nonce or not isinstance(expected_nonce, str) or not hmac.compare_digest(cookie_nonce, expected_nonce):
        return _cb_go(f"{back}?oauth=expired")
    if st["m"] == "link" and (user is None or user.id != st.get("u")):
        return _cb_go("/security?oauth=expired")
    if error or not code:
        return _cb_go(f"{back}?oauth=cancelled")
    prof = await oauth.fetch_profile(p, code, st["v"])
    if prof is None or not prof.subject:
        return _cb_go(f"{back}?oauth=failed")
    ident = (await db.execute(select(AuthIdentity).where(AuthIdentity.provider == p, AuthIdentity.subject == prof.subject))).scalars().first()

    if st["m"] == "link":
        if ident is not None:
            return _cb_go("/security?oauth=" + ("linked" if ident.user_id == st["u"] else "taken"))
        db.add(AuthIdentity(user_id=st["u"], provider=p, subject=prof.subject, email=prof.email, email_verified=prof.email_verified))
        await db.commit()
        return _cb_go("/security?oauth=linked")

    if ident is not None:
        u = await db.get(User, ident.user_id)
        if u is None or not u.is_active:
            return _cb_go("/login?oauth=failed")
        resp = _cb_go(await _existing_next(db, u, st.get("i"), st["n"]))
        _login(resp, u)
        return resp
    if not prof.email or not prof.email_verified:
        # X でメールが返らない人（q-x-noemail=A）: アカウントはまだ作らない
        # 提供元でメールの確認が済んでいない人も同じ。そのメールのアカウントを作らず、確認コードで確かめる（#425）
        agreed = bool(st.get("a"))
        pend = await onetime.put("oauth-pending", {"p": p, "s": prof.subject, "name": prof.name, "i": st.get("i"), "n": st["n"], "a": agreed}, ttl=1800)
        why = "&why=unverified" if prof.email else ""
        return _cb_go(f"/signup/email?pending={quote(pend)}" + ("&agreed=1" if agreed else "") + why)
    if await get_user_by_email(db, prof.email):
        return _cb_go("/login?oauth=exists")
    if not st.get("a"):
        # 同意せずに来た人: まだ作らない。同意の画面で同意したら作る（#306）
        pend = await onetime.put("oauth-terms", {"p": p, "s": prof.subject, "email": prof.email, "v": bool(prof.email_verified),
                                                 "name": prof.name, "i": st.get("i"), "n": st["n"]}, ttl=1800)
        return _cb_go(f"/signup/terms?pending={quote(pend)}")
    u, granted = await _create(db, prof.email, prof.email_verified, prof.name, p, prof.subject, st.get("i"), agreed=True)
    resp = _cb_go(_granted_next(granted, st["n"]))
    _login(resp, u)
    return resp


class PendingEmail(BaseModel):
    pending: str = Field(..., max_length=100)
    email: EmailStr


class PendingVerify(BaseModel):
    pending: str = Field(..., max_length=100)
    code: str = Field(..., max_length=10)
    agree_terms: bool = False  # 作成のページで同意していない人はここで同意する


class PendingTerms(BaseModel):
    pending: str = Field(..., max_length=100)
    agree_terms: bool = False


class PendingAuthResponse(AuthResponse):
    next: str = "/p"
    granted: list[int] = []


async def _existing_next(db: AsyncSession, u: User, invite: Optional[str], nxt: str) -> str:
    """招待リンクから既存のアカウントでログインした人: コードは使わず、プランのページの入力欄に入れて開く。"""
    if not invite or not settings.BILLING_ENABLED:
        return nxt
    from app.services import referrals
    code = referrals.normalize(invite)
    if len(code) != referrals.CODE_LEN or not set(code) <= set(referrals.ALPHABET) or await referrals.received(db, u):
        return nxt
    return f"/plan?invite={code}"


def _code_hash(code: str) -> str:
    return hmac.new(settings.SECRET_KEY.encode(), code.encode(), hashlib.sha256).hexdigest()


@router.post("/oauth/pending/email")
async def pending_email(request: Request, data: PendingEmail, db: AsyncSession = Depends(get_db)):
    await check_rate_limit(request, 3, "verify_email_send")
    pend = await onetime.take("oauth-pending", data.pending)
    if not pend:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="確認の期限が切れました。もう一度ログインしてください")
    if await get_user_by_email(db, str(data.email)):
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="このメールアドレスのアカウントがあります。ログインしてから連携してください")
    code = f"{secrets.randbelow(1_000_000):06d}"
    key = await onetime.put("oauth-pending", {**pend, "email": str(data.email), "h": _code_hash(code), "tries": 0}, ttl=1800)
    from app.services.email import send_verify_email
    send_verify_email(str(data.email), code, 30)
    return {"pending": key}


@router.post("/oauth/pending/verify", response_model=PendingAuthResponse)
async def pending_verify(request: Request, response: Response, data: PendingVerify, db: AsyncSession = Depends(get_db)):
    await check_rate_limit(request, 5, "verify_email")
    pend = await onetime.take("oauth-pending", data.pending)
    if not pend or "email" not in pend:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="確認の期限が切れました。もう一度ログインしてください")
    agreed = bool(pend.get("a")) or data.agree_terms
    if not agreed:  # 確認コードは使わずに残す（同意してから同じコードで押し直せる）
        await onetime.put("oauth-pending", pend, ttl=1800, key=data.pending)
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=TERMS_REQUIRED)
    if not hmac.compare_digest(pend["h"], _code_hash(data.code.strip())):
        tries = pend.get("tries", 0) + 1
        if tries < settings.EMAIL_VERIFY_MAX_ATTEMPTS:
            await onetime.put("oauth-pending", {**pend, "tries": tries}, ttl=1800, key=data.pending)
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="確認コードが正しくありません")
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="試行回数が上限に達しました。もう一度ログインしてください")
    if await get_user_by_email(db, pend["email"]):
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="このメールアドレスのアカウントがあります。ログインしてから連携してください")
    if (await db.execute(select(AuthIdentity.id).where(AuthIdentity.provider == pend["p"], AuthIdentity.subject == pend["s"]))).first():
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="このアカウントは連携済みです。ログインしてください")
    u, granted = await _create(db, pend["email"], True, pend.get("name"), pend["p"], pend["s"], pend.get("i"), agreed=True)
    _login(response, u)
    return PendingAuthResponse(access_token=generate_auth_token(u), token_type="bearer", user=UserResponse.model_validate(u),
                               next=_granted_next(granted, _safe_next(pend.get("n"))), granted=granted)


@router.post("/oauth/pending/terms", response_model=PendingAuthResponse)
async def pending_terms(request: Request, response: Response, data: PendingTerms, db: AsyncSession = Depends(get_db)):
    """外部ログインから同意せずに戻った人のアカウント作成（#306）。同意が無ければ作らず、鍵も残す。"""
    await check_rate_limit(request, settings.LOGIN_RATE_LIMIT_PER_MINUTE, "oauth_terms")
    if not data.agree_terms:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=TERMS_REQUIRED)
    pend = await onetime.take("oauth-terms", data.pending)
    if not pend:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="確認の期限が切れました。もう一度ログインしてください")
    if await get_user_by_email(db, pend["email"]):
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="このメールアドレスのアカウントがあります。ログインしてから連携してください")
    if (await db.execute(select(AuthIdentity.id).where(AuthIdentity.provider == pend["p"], AuthIdentity.subject == pend["s"]))).first():
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="このアカウントは連携済みです。ログインしてください")
    u, granted = await _create(db, pend["email"], pend.get("v", False), pend.get("name"), pend["p"], pend["s"], pend.get("i"), agreed=True)
    _login(response, u)
    return PendingAuthResponse(access_token=generate_auth_token(u), token_type="bearer", user=UserResponse.model_validate(u),
                               next=_granted_next(granted, _safe_next(pend.get("n"))), granted=granted)


@router.get("/identities")
async def identities(user: User = Depends(get_current_user), db: AsyncSession = Depends(get_db)):
    rows = (await db.execute(select(AuthIdentity).where(AuthIdentity.user_id == user.id).order_by(AuthIdentity.id))).scalars().all()
    started_external = (user.password_hash or "").startswith("!")
    return {"items": [{"provider": r.provider, "email": r.email, "removable": not started_external} for r in rows],
            "providers": {p: oauth.enabled(p) for p in oauth.PROVIDERS}}


@router.delete("/identities/{p}")
async def unlink(p: str, user: User = Depends(get_current_user), db: AsyncSession = Depends(get_db)):
    """外部ログインで始めた人は外せない（q-pass-linked）。パスワードで始めた人は外せる。"""
    if (user.password_hash or "").startswith("!"):
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="外部サービスで作成したアカウントは連携を解除できません")
    row = (await db.execute(select(AuthIdentity).where(AuthIdentity.user_id == user.id, AuthIdentity.provider == p))).scalars().first()
    if row is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="連携していません")
    await db.delete(row)
    await db.commit()
    return await identities(user, db)
