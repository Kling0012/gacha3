"""Discord の Bot で、リスナーの個人チャンネルへ結果を送る（#113〜#116）。

トークン・client id・client secret はサイト管理で入れた値か環境変数（services/site_secrets.get）。応答・ログ・例外の文に出さない。
"""
import asyncio
import base64
import hashlib
import hmac
import json
import logging
import re
import time
import unicodedata
from datetime import datetime, timezone
from typing import Optional
from urllib.parse import urlencode

import httpx

from app.config import settings
from app.services import site_secrets

log = logging.getLogger(__name__)

# チャンネルを見る(1024)・メッセージ送信(2048)・埋め込み(16384)・ファイル添付(32768)
PERMISSIONS = 1024 | 2048 | 16384 | 32768
MANAGE_CHANNELS = 16  # 個人チャンネルを新しく作る（#116）
MANAGE_ROLES = 268435456  # 権限の管理（作るチャンネルを非公開にする上書き）
CREATE_PERMISSIONS = MANAGE_CHANNELS | MANAGE_ROLES
VIEW, SEND, EMBED, ATTACH = 1024, 2048, 16384, 32768
PER_CATEGORY, PER_GUILD = 50, 500
TEXT_CHANNEL, CATEGORY = 0, 4


def enabled() -> bool:
    return bool(site_secrets.get("discord_bot_token") and site_secrets.get("discord_client_id") and site_secrets.get("discord_client_secret"))


def redirect_uri() -> str:
    return f"{settings.FRONTEND_URL.rstrip('/')}/discord/callback"


def _sign(raw: bytes) -> str:
    return hmac.new(settings.SECRET_KEY.encode(), raw, hashlib.sha256).hexdigest()[:32]


def make_state(project_id: Optional[int], user_id: int, ttl: int = 1800) -> str:
    # p は古いプロジェクトの画面からの招待だけ（配信者の画面からは付けない）
    body = {"u": user_id, "e": int(time.time()) + ttl} | ({"p": project_id} if project_id else {})
    raw = base64.urlsafe_b64encode(json.dumps(body).encode()).decode().rstrip("=")
    return f"{raw}.{_sign(raw.encode())}"


def read_state(state: str) -> Optional[dict]:
    try:
        raw, sig = state.split(".", 1)
        if not hmac.compare_digest(sig, _sign(raw.encode())):
            return None
        data = json.loads(base64.urlsafe_b64decode(raw + "=" * (-len(raw) % 4)))
        return data if data.get("e", 0) >= time.time() else None
    except Exception:
        return None


def invite_url(project_id: Optional[int], user_id: int) -> str:
    """チャンネルを作る権限（管理・権限の管理）も最初から求める（2026-11-22 利用者「最初からその権限を要求するように」）。"""
    q = {
        "client_id": site_secrets.get("discord_client_id"),
        "scope": "bot",
        "permissions": str(PERMISSIONS | CREATE_PERMISSIONS),
        "response_type": "code",
        "redirect_uri": redirect_uri(),
        "state": make_state(project_id, user_id),
    }
    return f"{settings.DISCORD_AUTHORIZE_URL}?{urlencode(q)}"


# Bot の GET の結果を少しだけ覚える（1 回ページを開くとチャンネル一覧を何度も読み、Discord の 429 に当たっていた、2026-11-22）
CACHE_SECONDS = 10
RETRY_MAX_SECONDS = 3.0
_cache: dict[str, tuple[float, int, object]] = {}


async def _request(method: str, path: str, *, json_body=None, form=None, bot=True) -> tuple[int, object]:
    """Discord の API。(status, json)。通信の失敗は (0, None)。
    Bot の GET は CACHE_SECONDS だけ同じ結果を返す。書き込み（GET 以外）をしたら覚えた物を全部捨てる。
    429 で待ち時間が RETRY_MAX_SECONDS 以内なら 1 回だけ待って出し直す。"""
    cacheable = bot and method == "GET"
    if cacheable:
        hit = _cache.get(path)
        if hit and time.monotonic() - hit[0] < CACHE_SECONDS:
            return hit[1], hit[2]
    elif bot:
        _cache.clear()
    headers = {"User-Agent": "GachaBox (https://github.com/Kling0012/gacha3, 1)"}
    if bot:
        headers["Authorization"] = f"Bot {site_secrets.get('discord_bot_token')}"
    try:
        for attempt in range(2):
            async with httpx.AsyncClient(timeout=8.0, follow_redirects=False) as c:
                r = await c.request(method, settings.DISCORD_API_BASE.rstrip("/") + path, headers=headers, json=json_body, data=form,
                                    auth=None if bot else (site_secrets.get("discord_client_id"), site_secrets.get("discord_client_secret")))
            try:
                body = r.json()
            except ValueError:
                body = None
            if r.status_code == 429 and attempt == 0:
                try:
                    wait = float((body or {}).get("retry_after") if isinstance(body, dict) else r.headers.get("retry-after") or 99)
                except (TypeError, ValueError):
                    wait = 99
                if wait <= RETRY_MAX_SECONDS:
                    await asyncio.sleep(wait)
                    continue
            break
        if cacheable and r.status_code == 200:
            _cache[path] = (time.monotonic(), r.status_code, body)
        return r.status_code, body
    except httpx.HTTPError as e:
        log.warning("discord api %s %s: %s", method, path.split("/")[1] if "/" in path else path, type(e).__name__)
        return 0, None


def reason(status: int) -> str:
    """画面に出す失敗の理由（秘密は含めない）。"""
    return {
        0: "Discord に接続できませんでした",
        401: "Bot の設定が正しくありません",
        403: "Bot にこのチャンネルの権限がありません",
        404: "チャンネルかサーバーが見つかりません",
        429: "Discord が混んでいます。少し待ってください",
    }.get(status, f"Discord に送れませんでした（{status}）")


async def exchange_code(code: str) -> Optional[dict]:
    """招待の code を交換して、Discord が返したサーバー {id, name} を得る（URL の guild_id は信じない）。"""
    status, body = await _request("POST", "/oauth2/token", bot=False, form={
        "grant_type": "authorization_code", "code": code, "redirect_uri": redirect_uri(),
    })
    if status != 200 or not isinstance(body, dict) or not isinstance(body.get("guild"), dict):
        return None
    g = body["guild"]
    return {"id": str(g.get("id")), "name": str(g.get("name") or "")[:100]}


async def list_channels(guild_id: str) -> tuple[int, list, dict]:
    """テキストチャンネルの一覧（カテゴリ順）と、カテゴリ id→名前。"""
    status, body = await _request("GET", f"/guilds/{guild_id}/channels")
    if status != 200 or not isinstance(body, list):
        return status or 0, [], {}
    cats = {str(c["id"]): c.get("name", "") for c in body if c.get("type") == CATEGORY}
    chans = [
        {"id": str(c["id"]), "name": c.get("name", ""), "parent_id": str(c["parent_id"]) if c.get("parent_id") else None,
         "category": cats.get(str(c.get("parent_id")), None), "position": c.get("position", 0)}
        for c in body if c.get("type") == TEXT_CHANNEL
    ]
    chans.sort(key=lambda c: (c["category"] or "", c["position"], c["name"]))
    return 200, chans, cats


async def count_all(guild_id: str) -> int:
    """サーバーの全部のチャンネル（カテゴリ・ボイス込み）の数。上限 500 の表示用。"""
    st, body = await _request("GET", f"/guilds/{guild_id}/channels")
    return len(body) if st == 200 and isinstance(body, list) else 0


async def post_message(channel_id: str, payload: dict) -> int:
    body = {k: v for k, v in payload.items() if k not in ("username",)}
    body["allowed_mentions"] = {"parse": []}
    status, _ = await _request("POST", f"/channels/{channel_id}/messages", json_body=body)
    return status


async def send_and_record(listener_id: int, channel_id: str, payload: dict) -> None:
    """回した後（応答の後）に送って、結果を人（listeners）に記録する。失敗しても抽選は取り消さない。"""
    from app.database import async_session_maker
    from app.models.listener import Listener

    status = await post_message(channel_id, payload)
    async with async_session_maker() as db:
        t = await db.get(Listener, listener_id)
        if t is None:
            return
        if 200 <= status < 300:
            t.discord_last_sent_at = datetime.now(timezone.utc)
            t.discord_last_error = None
        else:
            t.discord_last_error = reason(status)
        await db.commit()


MEMBERS_INTENT_MESSAGE = "Discord のメンバーを候補に出すには Developer Portal で Server Members Intent を有効にしてください"


async def list_member_names(guild_id: str) -> tuple[int, list]:
    """サーバーのメンバーの表示名（サーバーのニックネーム → 表示名 → ユーザー名）。Bot は除く。
    Server Members Intent が無いと Discord は 403 を返す。GET なので _request が CACHE_SECONDS 覚える。"""
    # shortcut: 先頭の 1000 人だけ（limit の上限）。1000 人を超えるサーバーが出たら after で続きを読む
    status, body = await _request("GET", f"/guilds/{guild_id}/members?limit=1000")
    if status != 200 or not isinstance(body, list):
        return status or 0, []
    names = []
    for m in body:
        u = m.get("user") or {}
        if u.get("bot"):
            continue
        n = (m.get("nick") or u.get("global_name") or u.get("username") or "").strip()
        if n:
            names.append(n[:40])
    return 200, names


PERMISSION_NAMES = {1024: "チャンネルを見る", 2048: "メッセージを送信", 16384: "埋め込みリンク", 32768: "ファイルを添付"}
CREATE_PERMISSION_NAMES = {MANAGE_CHANNELS: "チャンネルの管理", MANAGE_ROLES: "権限の管理"}
ADMINISTRATOR = 8


async def missing_permissions(guild_id: str, for_create: bool = False) -> Optional[list]:
    """サーバー全体での Bot の権限（@everyone と Bot の役職の和）で足りない物の名前。読めなければ None。
    チャンネルごとの上書きは見ない（送った時の失敗の記録で分かる）。"""
    s1, me = await _request("GET", "/users/@me")
    if s1 != 200 or not isinstance(me, dict):
        return None
    s2, member = await _request("GET", f"/guilds/{guild_id}/members/{me.get('id')}")
    s3, roles = await _request("GET", f"/guilds/{guild_id}/roles")
    if s2 != 200 or s3 != 200 or not isinstance(member, dict) or not isinstance(roles, list):
        return None
    mine = set(str(r) for r in member.get("roles") or []) | {str(guild_id)}  # @everyone の id はサーバーの id
    perms = 0
    for r in roles:
        if str(r.get("id")) in mine:
            perms |= int(r.get("permissions") or 0)
    if perms & ADMINISTRATOR:
        return []
    names = {**PERMISSION_NAMES, **(CREATE_PERMISSION_NAMES if for_create else {})}
    return [name for bit, name in names.items() if not perms & bit]


def channel_name(name: str) -> str:
    """Discord のテキストチャンネル名の規則に合わせる: 小文字・空白は -・使えない記号は除く・100 文字まで。"""
    s = unicodedata.normalize("NFKC", name or "").lower()
    s = re.sub(r"\s+", "-", s.strip())
    s = re.sub(r"[^\w\-]", "", s)
    s = re.sub(r"-{2,}", "-", s).strip("-")
    return s[:100]


async def _bot_user_id() -> Optional[str]:
    st, me = await _request("GET", "/users/@me")
    return str(me["id"]) if st == 200 and isinstance(me, dict) and me.get("id") else None


class CreateError(Exception):
    def __init__(self, message: str):
        super().__init__(message)
        self.message = message


FULL_MESSAGE = "カテゴリがいっぱいです。Discord で新しいカテゴリを作って選んでください"


async def create_personal_channel(guild_id: str, category_ids: list, listener_name: str) -> dict:
    """リスナーの個人チャンネルを、選んだカテゴリの中で空きのある最初の物に必ず新しく作る（同じ名前があっても使わない。
    結び付けは target の ID ↔ チャンネルの ID）。非公開（@everyone は見えない・Bot だけ）。カテゴリは作らない。"""
    name = channel_name(listener_name)
    if not name:
        raise CreateError("チャンネルの名前にできる文字がありません")
    st, body = await _request("GET", f"/guilds/{guild_id}/channels")
    if st != 200 or not isinstance(body, list):
        raise CreateError(reason(st))
    if len(body) >= PER_GUILD:
        raise CreateError(f"サーバーのチャンネルが上限（{PER_GUILD}）です")
    cats = {str(c["id"]) for c in body if c.get("type") == CATEGORY}
    chosen = [str(x) for x in (category_ids or []) if str(x) in cats]
    if not chosen:
        raise CreateError("作る先のカテゴリが見つかりません。設定で選び直してください")
    parent = next((cid for cid in chosen if sum(1 for c in body if str(c.get("parent_id")) == cid) < PER_CATEGORY), None)
    if parent is None:
        raise CreateError(FULL_MESSAGE)
    bot_id = await _bot_user_id()
    overwrites = [{"id": str(guild_id), "type": 0, "allow": "0", "deny": str(VIEW)}]  # @everyone の id はサーバーの id
    if bot_id:
        overwrites.append({"id": bot_id, "type": 1, "allow": str(VIEW | SEND | EMBED | ATTACH), "deny": "0"})
    st, ch = await _request("POST", f"/guilds/{guild_id}/channels", json_body={
        "name": name, "type": TEXT_CHANNEL, "parent_id": parent, "permission_overwrites": overwrites})
    if st not in (200, 201) or not isinstance(ch, dict):
        raise CreateError("Bot に「チャンネルの管理」「権限の管理」がありません。Discord のページの「招待し直す」から権限を設定し直してください" if st == 403 else reason(st))
    return {"id": str(ch["id"]), "name": ch.get("name", name)}


async def send_if_set(project_id: int, target_id: int, payload: dict, payload_no_link: Optional[dict] = None) -> None:
    """回した後（応答の後）: 送り先があれば送る。結果はメンバーに記録。チャンネルは作らない。
    配信者がリンクを付けない設定なら payload_no_link を送る。サーバーをつないでいなければ送らない。"""
    from app.database import async_session_maker
    from app.models.listener import Listener
    from app.models.project import Project
    from app.models.target import Target
    from app.models.user import User

    async with async_session_maker() as db:
        p = await db.get(Project, project_id)
        t = await db.get(Target, target_id)
        if p is None or t is None or not t.listener_id:
            return
        u = await db.get(User, p.created_by)
        lis = await db.get(Listener, t.listener_id)
        if u is None or lis is None or not lis.discord_channel_id:
            return
        from app.services.discord_guilds import guilds_of
        if not await guilds_of(db, u):
            return
        await db.commit()
        lid, cid = lis.id, lis.discord_channel_id
        body = payload_no_link if (u.discord_send_link is False and payload_no_link is not None) else payload
    await send_and_record(lid, cid, body)


async def send_feed(project_id: int, payload: dict) -> None:
    """回した後（応答の後）: プロジェクトに結果を流すチャンネルがあれば送る。失敗はプロジェクトに記録（抽選は取り消さない）。
    受け取りリンクは付けない（誰でも見るチャンネルに個人の受け取りページを出さない）。そのサーバーを外していたら送らない。"""
    from app.database import async_session_maker
    from app.models.project import Project
    from app.models.user import User
    from app.services.discord_guilds import guilds_of

    async with async_session_maker() as db:
        p = await db.get(Project, project_id)
        if p is None or not p.discord_feed_channel_id:
            return
        u = await db.get(User, p.created_by)
        if u is None or p.discord_feed_guild_id not in {g.guild_id for g in await guilds_of(db, u)}:
            return
        await db.commit()
        cid = p.discord_feed_channel_id
    status = await post_message(cid, payload)
    async with async_session_maker() as db:
        p = await db.get(Project, project_id)
        if p is None:
            return
        p.discord_feed_last_error = None if 200 <= status < 300 else reason(status)
        await db.commit()
