"""5 分などの短い間だけ持つ 1 回きりの値（パスキーの challenge・外部ログインの state）。Redis、無ければメモリ。"""
import json
import secrets
import time
from typing import Optional

_mem: dict[str, tuple[float, str]] = {}


async def put(kind: str, value: dict, ttl: int = 300, key: str | None = None) -> str:
    """key を渡すと同じ鍵で置き直す（確認コードの打ち間違いで続けて使う時）。"""
    from app.middleware.rate_limit import _get_redis
    key = key or secrets.token_urlsafe(24)
    data = json.dumps(value)
    r = await _get_redis()
    if r:
        try:
            await r.set(f"onetime:{kind}:{key}", data, ex=ttl)
            return key
        except Exception:
            pass
    _mem[f"{kind}:{key}"] = (time.time() + ttl, data)
    return key


async def take(kind: str, key: str) -> Optional[dict]:
    """取り出して消す（2 回目は None）。"""
    from app.middleware.rate_limit import _get_redis
    if not key or len(key) > 100:
        return None
    r = await _get_redis()
    if r:
        try:
            data = await r.getdel(f"onetime:{kind}:{key}")
            if data is not None:
                return json.loads(data)
        except Exception:
            pass
    hit = _mem.pop(f"{kind}:{key}", None)
    if hit and hit[0] > time.time():
        return json.loads(hit[1])
    return None
