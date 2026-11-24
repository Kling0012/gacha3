"""外部ログイン Google・Discord・X（2026-11-24 設計案 v13、OAuth 2.0 の Authorization Code ＋ PKCE S256）。

- 同じ (provider, subject) のつなぎがあればその人でログイン。
- 無ければ、同じメールのアカウントがあれば止める（勝手に結び付けない、k14）。無ければアカウントを作る（パスワードなし）。
- X でメールが返らない人は、アカウントを作らずにメールの入力と確認コードへ（q-x-noemail=A）。
外部への要求は _post・_get の 2 つだけ（試験はここを差し替える）。
"""
import base64
import hashlib
import secrets
from dataclasses import dataclass
from typing import Optional
from urllib.parse import urlencode

import httpx

from app.config import settings


@dataclass
class Provider:
    name: str
    authorize: str
    token: str
    userinfo: str
    scope: str
    basic_auth: bool = False


PROVIDERS = {
    "google": Provider("google", "https://accounts.google.com/o/oauth2/v2/auth", "https://oauth2.googleapis.com/token",
                       "https://openidconnect.googleapis.com/v1/userinfo", "openid email profile"),
    "discord": Provider("discord", "https://discord.com/oauth2/authorize", "https://discord.com/api/oauth2/token",
                        "https://discord.com/api/users/@me", "identify email"),
    "x": Provider("x", "https://x.com/i/oauth2/authorize", "https://api.x.com/2/oauth2/token",
                  "https://api.x.com/2/users/me?user.fields=confirmed_email,name,username", "tweet.read users.read users.email",
                  basic_auth=True),
}


def creds(p: str) -> tuple[str, str]:
    if p == "google":
        return settings.GOOGLE_CLIENT_ID, settings.GOOGLE_CLIENT_SECRET
    if p == "discord":
        # Bot と同じアプリ。鍵は管理画面（site_secrets）に入れた値が先、無ければ環境変数（Bot と同じ読み方）
        from app.services import site_secrets
        if not settings.DISCORD_LOGIN_ENABLED:
            return "", ""
        return site_secrets.get("discord_client_id"), site_secrets.get("discord_client_secret")
    if p == "x":
        return settings.X_CLIENT_ID, settings.X_CLIENT_SECRET
    return "", ""


def enabled(p: str) -> bool:
    cid, sec = creds(p)
    return p in PROVIDERS and bool(cid and sec)


def base() -> str:
    return (settings.OAUTH_REDIRECT_BASE or settings.FRONTEND_URL).rstrip("/")


def redirect_uri(p: str) -> str:
    return f"{base()}/api/auth/oauth/{p}/callback"


def pkce() -> tuple[str, str]:
    verifier = secrets.token_urlsafe(48)
    challenge = base64.urlsafe_b64encode(hashlib.sha256(verifier.encode()).digest()).rstrip(b"=").decode()
    return verifier, challenge


def authorize_url(p: str, state: str, challenge: str) -> str:
    pr = PROVIDERS[p]
    q = {"response_type": "code", "client_id": creds(p)[0], "redirect_uri": redirect_uri(p), "scope": pr.scope,
         "state": state, "code_challenge": challenge, "code_challenge_method": "S256"}
    if p == "google":
        q["prompt"] = "select_account"
    return f"{pr.authorize}?{urlencode(q)}"


async def _post(url: str, data: dict, auth: Optional[tuple[str, str]] = None) -> tuple[int, dict]:
    async with httpx.AsyncClient(timeout=10) as c:
        r = await c.post(url, data=data, auth=auth, headers={"Accept": "application/json"})
        try:
            return r.status_code, r.json()
        except Exception:
            return r.status_code, {}


async def _get(url: str, token: str) -> tuple[int, dict]:
    async with httpx.AsyncClient(timeout=10) as c:
        r = await c.get(url, headers={"Authorization": f"Bearer {token}", "Accept": "application/json"})
        try:
            return r.status_code, r.json()
        except Exception:
            return r.status_code, {}


@dataclass
class Profile:
    subject: str
    email: Optional[str]
    email_verified: bool
    name: Optional[str]


async def fetch_profile(p: str, code: str, verifier: str) -> Optional[Profile]:
    pr = PROVIDERS[p]
    cid, sec = creds(p)
    data = {"grant_type": "authorization_code", "code": code, "redirect_uri": redirect_uri(p), "code_verifier": verifier}
    if pr.basic_auth:
        st, tok = await _post(pr.token, {**data, "client_id": cid}, auth=(cid, sec))
    else:
        st, tok = await _post(pr.token, {**data, "client_id": cid, "client_secret": sec})
    access = tok.get("access_token") if st == 200 else None
    if not access:
        return None
    st, info = await _get(pr.userinfo, access)
    if st != 200:
        return None
    if p == "google":
        return Profile(str(info.get("sub") or ""), info.get("email"), bool(info.get("email_verified")), info.get("name"))
    if p == "discord":
        return Profile(str(info.get("id") or ""), info.get("email"), bool(info.get("verified")),
                       info.get("global_name") or info.get("username"))
    d = info.get("data") or {}
    email = d.get("confirmed_email")
    return Profile(str(d.get("id") or ""), email, bool(email), d.get("name") or d.get("username"))
