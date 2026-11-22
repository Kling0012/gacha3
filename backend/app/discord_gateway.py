"""Discord の Bot の常駐する本体（2026-11-22 利用者「DiscordBot を作り上げ、自動起動するように」）。

`python -m app.discord_gateway` で動く。Web（uvicorn）とは別の入れ物で、restart: unless-stopped で自動で起き直す。
- Discord の Gateway に繋ぎっぱなしにして Bot をオンラインにする（intents は GUILDS だけ＝特別な許可は要らない）。
- トークンはサイト管理で入れた値か環境変数（services/site_secrets）。入れ替えたら繋ぎ直す。無ければ待つ。
- 状態（接続中・Bot の名前・サーバー数・トークンの誤り）は Redis の discord:gateway に置き、サイト管理の画面に出す。
- メッセージを送る・チャンネルを作るのは今まで通り Web の側（REST）。ここは送らない。
- トークンはログ・状態・例外の文に出さない。
"""
import asyncio
import hashlib
import json
import logging
import random
import time
from typing import Optional

import httpx
import websockets

from app.config import settings
from app.services import site_secrets

log = logging.getLogger("discord_gateway")

INTENTS = 1  # GUILDS
STATUS_KEY = "discord:gateway"
STATUS_TTL = 180
CHECK_SECONDS = 30
FATAL_CLOSE = {4004: "bad_token", 4010: "bad_config", 4011: "sharding_required", 4012: "bad_config", 4013: "bad_intents", 4014: "bad_intents"}
RESUMABLE_NOT = {4007, 4009}  # シーケンスの誤り・時間切れ: 新しく IDENTIFY


def token_fingerprint(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()[:12] if token else ""


class Session:
    """Gateway の 1 本の接続の決め事（ネットワークを持たない。試験で中身を確かめる）。"""

    def __init__(self, token: str, session_id: Optional[str] = None, seq: Optional[int] = None):
        self.token = token
        self.session_id = session_id
        self.seq = seq
        self.heartbeat_interval: Optional[float] = None
        self.acked = True
        self.user: Optional[str] = None
        self.guilds: set[str] = set()
        self.resume_url: Optional[str] = None
        self.ready = False

    def hello(self, data: dict) -> dict:
        """HELLO を受けて、IDENTIFY か RESUME を返す。"""
        self.heartbeat_interval = data["heartbeat_interval"] / 1000
        if self.session_id and self.seq is not None:
            return {"op": 6, "d": {"token": self.token, "session_id": self.session_id, "seq": self.seq}}
        return {"op": 2, "d": {
            "token": self.token, "intents": INTENTS,
            "properties": {"os": "linux", "browser": "gachabox", "device": "gachabox"},
            "presence": {"status": "online", "afk": False, "since": None, "activities": [{"name": "ガチャボックス", "type": 0}]},
        }}

    def heartbeat(self) -> dict:
        self.acked = False
        return {"op": 1, "d": self.seq}

    def handle(self, msg: dict) -> Optional[str | dict]:
        """受けた 1 通を処理する。返り値: 送る物（dict）か、'reconnect'・'identify' の指示か None。"""
        if msg.get("s") is not None:
            self.seq = msg["s"]
        op = msg.get("op")
        if op == 11:
            self.acked = True
        elif op == 1:
            return {"op": 1, "d": self.seq}
        elif op == 7:
            return "reconnect"
        elif op == 9:
            if not msg.get("d"):  # 再開できない: 新しく
                self.session_id = None
                self.seq = None
                return "identify"
            return "reconnect"
        elif op == 0:
            t, d = msg.get("t"), msg.get("d") or {}
            if t == "READY":
                self.ready = True
                self.session_id = d.get("session_id")
                self.resume_url = d.get("resume_gateway_url")
                u = d.get("user") or {}
                self.user = u.get("global_name") or u.get("username")
                self.guilds = {str(g["id"]) for g in d.get("guilds", []) if "id" in g}
            elif t == "RESUMED":
                self.ready = True
            elif t == "GUILD_CREATE":
                self.guilds.add(str(d.get("id")))
            elif t == "GUILD_DELETE" and not d.get("unavailable"):
                self.guilds.discard(str(d.get("id")))
        return None

    def status(self) -> dict:
        return {"state": "online" if self.ready else "connecting", "user": self.user, "guilds": len(self.guilds), "at": int(time.time())}


async def write_status(r, st: dict) -> None:
    try:
        await r.set(STATUS_KEY, json.dumps(st, ensure_ascii=False), ex=STATUS_TTL)
    except Exception as e:  # Redis が無くても Bot は動かす
        log.warning("status write failed: %s", type(e).__name__)


async def read_status() -> Optional[dict]:
    """サイト管理の画面用。読めなければ None（＝止まっている）。"""
    import redis.asyncio as aioredis
    try:
        r = aioredis.from_url(settings.REDIS_URL, decode_responses=True)
        try:
            v = await r.get(STATUS_KEY)
        finally:
            await r.aclose()
        return json.loads(v) if v else None
    except Exception:
        return None


async def current_token() -> str:
    from app.database import async_session_maker
    try:
        async with async_session_maker() as db:
            await site_secrets.load(db)
    except Exception as e:
        log.warning("site secrets load failed: %s", type(e).__name__)
    return site_secrets.get("discord_bot_token")


async def gateway_url(token: str) -> tuple[int, Optional[str]]:
    try:
        async with httpx.AsyncClient(timeout=10.0) as c:
            r = await c.get(settings.DISCORD_API_BASE.rstrip("/") + "/gateway/bot", headers={"Authorization": f"Bot {token}", "User-Agent": "GachaBox (https://github.com/Kling0012/gacha3, 1)"})
        return r.status_code, (r.json().get("url") if r.status_code == 200 else None)
    except httpx.HTTPError as e:
        log.warning("gateway url: %s", type(e).__name__)
        return 0, None


async def run_once(r, token: str, sess: Session, url: str) -> Optional[str]:
    """1 本の接続。戻り値: 'reconnect'（再開してよい）・'identify'（新しく）・'token_changed'・致命的な状態名。"""
    fp = token_fingerprint(token)
    async with websockets.connect(f"{url}?v=10&encoding=json", max_size=2 ** 23, open_timeout=15, close_timeout=5) as ws:
        hello = json.loads(await ws.recv())
        await ws.send(json.dumps(sess.hello(hello["d"])))
        loop = asyncio.get_running_loop()
        next_beat = loop.time() + sess.heartbeat_interval * random.random()
        next_check = loop.time() + CHECK_SECONDS
        while True:
            now = loop.time()
            if now >= next_beat:
                if not sess.acked:
                    log.warning("heartbeat not acked; reconnecting")
                    return "reconnect"
                await ws.send(json.dumps(sess.heartbeat()))
                next_beat = now + sess.heartbeat_interval
                await write_status(r, sess.status())
            if now >= next_check:
                next_check = now + CHECK_SECONDS
                if token_fingerprint(await current_token()) != fp:
                    log.info("token changed; reconnecting")
                    return "token_changed"
            try:
                raw = await asyncio.wait_for(ws.recv(), timeout=max(0.1, min(next_beat, next_check) - loop.time()))
            except asyncio.TimeoutError:
                continue
            except websockets.ConnectionClosed as e:
                code = e.rcvd.code if e.rcvd else None
                if code in FATAL_CLOSE:
                    return FATAL_CLOSE[code]
                return "identify" if code in RESUMABLE_NOT else "reconnect"
            msg = json.loads(raw)
            was_ready = sess.ready
            act = sess.handle(msg)
            if sess.ready and not was_ready:
                log.info("online as %s (%d guilds)", sess.user, len(sess.guilds))
                await write_status(r, sess.status())
            if msg.get("t") in ("GUILD_CREATE", "GUILD_DELETE"):
                await write_status(r, sess.status())
            if isinstance(act, dict):
                await ws.send(json.dumps(act))
            elif act:
                return act


async def main() -> None:
    import redis.asyncio as aioredis
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s %(message)s")
    r = aioredis.from_url(settings.REDIS_URL, decode_responses=True)
    sess: Optional[Session] = None
    backoff = 1
    while True:
        token = await current_token()
        if not token:
            await write_status(r, {"state": "no_token", "user": None, "guilds": 0, "at": int(time.time())})
            sess = None
            await asyncio.sleep(CHECK_SECONDS)
            continue
        if sess is None or sess.token != token:
            sess = Session(token)
        url = sess.resume_url if (sess.session_id and sess.resume_url) else None
        if not url:
            code, url = await gateway_url(token)
            if code == 401:
                log.warning("token rejected by Discord")
                await write_status(r, {"state": "bad_token", "user": None, "guilds": 0, "at": int(time.time())})
                await asyncio.sleep(60)
                continue
            if not url:
                await asyncio.sleep(min(backoff, 60)); backoff = min(backoff * 2, 60)
                continue
        try:
            result = await run_once(r, token, sess, url)
        except (OSError, websockets.WebSocketException, asyncio.TimeoutError, json.JSONDecodeError) as e:
            log.warning("gateway connection: %s", type(e).__name__)
            result = "reconnect"
        sess.ready = False
        log.info("connection ended: %s", result)
        if result in ("bad_token", "bad_config", "bad_intents", "sharding_required"):
            await write_status(r, {"state": result, "user": sess.user, "guilds": 0, "at": int(time.time())})
            sess = None
            await asyncio.sleep(60)
            continue
        if result in ("identify", "token_changed"):
            sess = None
        backoff = 1 if result != "reconnect" else min(backoff * 2, 30)
        await asyncio.sleep(backoff if result == "reconnect" else 1)


if __name__ == "__main__":
    asyncio.run(main())
