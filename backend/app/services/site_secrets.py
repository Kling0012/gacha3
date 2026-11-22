"""サイトの秘密の設定（2026-11-22 利用者「トークンはサイト管理から入れられるように」）。

- 画面（super_admin）から入れた値は site_secrets に暗号化して持つ。鍵は SECRET_KEY から作る。
- 使う値は「画面から入れた値があればそれ、無ければ環境変数（settings）」。本番は環境変数のままなので動きは変わらない。
- 値は応答・ログに出さない。読めない（鍵が変わった等）値は無いものとして環境変数に戻る。
- 動いている worker ごとに写しを持ち、lifespan の見回りで数秒おきに読み直す（保存した worker はすぐ反映）。
"""
import asyncio
import base64
import hashlib
import logging
from typing import Optional

from cryptography.fernet import Fernet, InvalidToken
from sqlalchemy import delete, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import settings
from app.models.site_secret import SiteSecret

log = logging.getLogger(__name__)

# 画面で入れられる鍵 → 環境変数の名前
KEYS = {
    "discord_bot_token": "DISCORD_BOT_TOKEN",
    "discord_client_id": "DISCORD_CLIENT_ID",
    "discord_client_secret": "DISCORD_CLIENT_SECRET",
}
REFRESH_SECONDS = 15

_cache: dict[str, str] = {}


def _fernet() -> Fernet:
    k = hashlib.sha256(b"gacha3-site-secrets:" + settings.SECRET_KEY.encode()).digest()
    return Fernet(base64.urlsafe_b64encode(k))


def encrypt(value: str) -> str:
    return _fernet().encrypt(value.encode()).decode()


def decrypt(token: str) -> Optional[str]:
    try:
        return _fernet().decrypt(token.encode()).decode()
    except (InvalidToken, ValueError):
        return None


def get(key: str) -> str:
    """使う値: 画面から入れた値 → 環境変数。"""
    v = _cache.get(key)
    return v if v else getattr(settings, KEYS[key], "") or ""


def status() -> dict:
    """値は返さない。入っているか（configured）と、画面から入れた値か（saved）だけ。"""
    return {k: {"configured": bool(get(k)), "saved": bool(_cache.get(k))} for k in KEYS}


async def load(db: AsyncSession) -> None:
    rows = (await db.execute(select(SiteSecret))).scalars().all()
    fresh: dict[str, str] = {}
    for r in rows:
        if r.key not in KEYS:
            continue
        v = decrypt(r.value_enc)
        if v is None:
            log.warning("site secret %s cannot be decrypted; using the environment", r.key)
            continue
        fresh[r.key] = v
    _cache.clear()
    _cache.update(fresh)


async def save(db: AsyncSession, values: dict[str, Optional[str]]) -> None:
    """values: 鍵 → 新しい値（空でない文字列）か None（消す＝環境変数に戻る）。"""
    for k, v in values.items():
        if k not in KEYS:
            continue
        row = await db.get(SiteSecret, k)
        if v is None:
            if row is not None:
                await db.execute(delete(SiteSecret).where(SiteSecret.key == k))
            continue
        if row is None:
            db.add(SiteSecret(key=k, value_enc=encrypt(v)))
        else:
            row.value_enc = encrypt(v)
    await db.commit()
    await load(db)


async def refresh_loop() -> None:
    from app.database import async_session_maker
    while True:
        try:
            async with async_session_maker() as db:
                await load(db)
        except asyncio.CancelledError:
            raise
        except Exception as e:  # 表がまだ無い（migration 前）など。値は出さない
            log.warning("site secrets refresh failed: %s", type(e).__name__)
        await asyncio.sleep(REFRESH_SECONDS)
