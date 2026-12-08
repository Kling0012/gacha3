"""
Rate limiting middleware for authentication and download endpoints.
Uses Redis for persistent, multi-worker-safe rate limiting.
Falls back to in-memory if Redis is unavailable.
"""
import ipaddress
import time
import uuid
import logging
from collections import defaultdict
from fastapi import Request, HTTPException, status
from fastapi.responses import JSONResponse
from starlette.middleware.base import BaseHTTPMiddleware
from typing import Dict, Optional

from app.config import settings

logger = logging.getLogger(__name__)

# Redis client (initialized lazily)
_redis_client = None


async def _get_redis():
    """Get or create Redis client. Returns None if Redis is unavailable."""
    global _redis_client
    if _redis_client is not None:
        return _redis_client
    try:
        import redis.asyncio as aioredis
        client = aioredis.from_url(settings.REDIS_URL, decode_responses=True)
        await client.ping()
        _redis_client = client
        logger.info("Redis rate limiter connected.")
        return _redis_client
    except Exception as e:
        logger.warning(f"Redis unavailable, falling back to in-memory rate limiting: {e}")
        return None


# In-memory fallback store
_fallback_store: Dict[str, list] = defaultdict(list)


def _get_trusted_proxies() -> tuple:
    """TRUSTED_PROXY_IPS を番地の範囲（CIDR・単一の IP）と、IP として読めない名前に分ける（uvicorn 0.30 の _TrustedHosts と同じ）。"""
    networks, names = [], set()
    for item in settings.TRUSTED_PROXY_IPS.split(","):
        item = item.strip()
        if not item:
            continue
        try:
            networks.append(ipaddress.ip_network(item, strict=False))
        except ValueError:
            names.add(item)
    return networks, names


def _is_trusted_proxy(host: str, trusted: tuple) -> bool:
    networks, names = trusted
    if host in names:
        return True
    try:
        addr = ipaddress.ip_address(host)
    except ValueError:
        return False
    return any(addr in net for net in networks)


def _get_client_ip(request: Request) -> str:
    """
    回数制限で数える接続元の IP。
    接続元が信頼できる中継の時だけ X-Forwarded-For を右から読み、中継の番地を飛ばした最初の番地を使う
    （左端と X-Real-IP は送る人が書けるので信じない。uvicorn の proxy_headers と同じ決め方）。
    見つからない時（全部が中継）と、接続元が中継でない時は接続元の IP。
    """
    direct_ip = request.client.host if request.client else "unknown"
    trusted = _get_trusted_proxies()
    if _is_trusted_proxy(direct_ip, trusted):
        hops = ",".join(request.headers.getlist("X-Forwarded-For")).split(",")
        for host in reversed([h.strip() for h in hops]):
            if host and not _is_trusted_proxy(host, trusted):
                return host
    return direct_ip


async def _is_rate_limited_redis(redis, key: str, limit: int, window: int = 60) -> bool:
    """Check rate limit using Redis sliding window counter."""
    try:
        pipe = redis.pipeline()
        now = time.time()
        window_start = now - window

        pipe.zremrangebyscore(key, 0, window_start)
        # メンバーは要求ごとに別の値（同じ秒の要求が 1 つに重なって 1 回と数えないように、#233）
        pipe.zadd(key, {f"{now:.6f}-{uuid.uuid4().hex[:8]}": now})
        pipe.zcard(key)
        pipe.expire(key, window)
        results = await pipe.execute()

        count = results[2]
        return count > limit
    except Exception as e:
        logger.warning(f"Redis rate limit check failed: {e}")
        return False


def _is_rate_limited_memory(key: str, limit: int, window: int = 60) -> bool:
    """In-memory fallback rate limiter."""
    now = time.time()
    window_start = now - window
    _fallback_store[key] = [ts for ts in _fallback_store[key] if ts > window_start]
    if len(_fallback_store[key]) >= limit:
        return True
    _fallback_store[key].append(now)
    return False


async def check_rate_limit(request: Request, limit: int, prefix: str, window: int = 60, ident: Optional[str] = None,
                           detail: str = "リクエスト回数が多すぎます。しばらく待ってから再度お試しください。") -> None:
    """
    Check rate limit for the given request.
    Raises HTTP 429 if limit exceeded.
    window は秒、ident は数える単位（既定は IP。端末ごとに数える時は端末の目印のハッシュを渡す）。
    """
    key = f"ratelimit:{prefix}:{ident if ident is not None else _get_client_ip(request)}"

    redis = await _get_redis()
    if redis:
        limited = await _is_rate_limited_redis(redis, key, limit, window)
    else:
        limited = _is_rate_limited_memory(key, limit, window)

    if limited:
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail=detail,
            headers={"Retry-After": str(window)},
        )


class RateLimitMiddleware(BaseHTTPMiddleware):
    """
    Rate limiting middleware for authentication and download endpoints.
    """

    async def dispatch(self, request: Request, call_next):
        """Apply rate limiting to specific endpoints."""
        path = request.url.path
        method = request.method

        try:
            if path == "/api/auth/login" and method == "POST":
                await check_rate_limit(
                    request, settings.LOGIN_RATE_LIMIT_PER_MINUTE, "login"
                )

            # Password reset rate limits
            if path == "/api/auth/forgot-password" and method == "POST":
                # 3 requests per minute - strict to prevent email spam
                await check_rate_limit(request, 3, "forgot_password")

            if path == "/api/auth/reset-password" and method == "POST":
                # 5 requests per minute - prevent brute force on 6-digit code
                await check_rate_limit(request, 5, "reset_password")
        except HTTPException as exc:
            return JSONResponse(
                status_code=exc.status_code,
                content={"detail": exc.detail},
                headers=exc.headers,
            )

        return await call_next(request)



# --- /s/{code}（短い受け取りリンク）: 存在しない code（失敗）だけを数える ---
# 正しい code は数えない・止めない（同じ人が何度開いても、同じ回線から大勢が開いても止まらない）。
# 失敗が続いた IP だけ、一定時間「失敗の応答」を 429 にする。正しい code の判定はこれより先。
_short_fail_memory: Dict[str, list] = defaultdict(list)
_short_block_memory: Dict[str, float] = {}


async def short_link_blocked(request: Request) -> bool:
    ip = _get_client_ip(request)
    redis = await _get_redis()
    if redis:
        try:
            return bool(await redis.exists(f"shortblock:{ip}"))
        except Exception as e:  # Redis が落ちていても受け取りは止めない
            logger.warning(f"Redis short-link block check failed: {e}")
            return False
    until = _short_block_memory.get(ip)
    if until and until > time.time():
        return True
    _short_block_memory.pop(ip, None)
    return False


async def record_short_link_failure(request: Request) -> None:
    ip = _get_client_ip(request)
    limit, window, block = settings.SHORT_LINK_FAIL_LIMIT, settings.SHORT_LINK_FAIL_WINDOW_SECONDS, settings.SHORT_LINK_BLOCK_SECONDS
    redis = await _get_redis()
    if redis:
        try:
            key = f"shortfail:{ip}"
            count = await redis.incr(key)
            if count == 1:
                await redis.expire(key, window)
            if count >= limit:
                await redis.set(f"shortblock:{ip}", "1", ex=block)
                await redis.delete(key)
            return
        except Exception as e:
            logger.warning(f"Redis short-link failure count failed: {e}")
            return
    now = time.time()
    fails = [t for t in _short_fail_memory[ip] if t > now - window] + [now]
    if len(fails) >= limit:
        _short_block_memory[ip] = now + block
        fails = []
    _short_fail_memory[ip] = fails
