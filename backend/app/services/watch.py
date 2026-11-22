"""ウォッチパーティー（2026-11-22 C-9）: 配信者が回した結果を、共有 URL を開いた見る人へリアルタイムに届ける。

届け方は Redis の pub/sub（uvicorn が複数でも届く）。最後の KEEP 件は Redis の list に覚え、開いた時・繋ぎ直した時に出す。
Redis が無い時（試験・1 台の開発）は、この process の中のキューで代わりにする。
出すのはメンバー名・ガチャ名・景品ごとの個数とレアリティだけ（受け取りリンク・dl_token・メールは出さない）。
"""
from __future__ import annotations

import asyncio
import json
import logging
import re
import secrets
from collections import deque
from typing import AsyncIterator, Dict, Optional

from app.middleware.rate_limit import _get_redis
from app.utils.short_code import ALPHABET

logger = logging.getLogger(__name__)

KEEP = 20
LOG_TTL = 86400
HEARTBEAT = 15.0
# 受け取りの short_code と同じ作り方で長くした物（62^22 ≒ 2^131 通り）
CODE_LENGTH = 22
PATTERN = re.compile(rf"^[A-Za-z0-9]{{{CODE_LENGTH}}}$")


def new_code() -> str:
    return "".join(secrets.choice(ALPHABET) for _ in range(CODE_LENGTH))


def payload(result: dict, items: list) -> dict:
    """1 回の引き（景品ごとのまとめ）。1 万連でも景品の種類の数だけ。"""
    return {
        "type": "roll",
        "member": result.get("target_name") or "",
        "gacha": result.get("gacha_set_name") or "",
        "rolls": sum(int(i["count"]) for i in items),
        "items": [{"prize_id": i["prize_id"], "prize_name": i["prize_name"], "is_lose": i["is_lose"], "tag": i["tag"],
                   "count": i["count"], "pity_count": i["pity_count"]} for i in items],
    }


# Redis が無い時の代わり: code ごとの通し番号・最後の KEEP 件・聞いている人のキュー
_mem: Dict[str, dict] = {}


def _box(code: str) -> dict:
    return _mem.setdefault(code, {"n": 0, "log": deque(maxlen=KEEP), "subs": set()})


def _keys(code: str) -> tuple[str, str, str]:
    return f"watch:{code}", f"watch:{code}:log", f"watch:{code}:n"


async def publish(code: str, ev: dict, keep: bool = True) -> None:
    """見る人へ送る。keep=False（終わりの合図）は覚えない。失敗しても抽選は取り消さない。"""
    try:
        r = await _get_redis()
        if r is None:
            b = _box(code)
            if keep:
                b["n"] += 1
                ev = {**ev, "id": b["n"]}
                b["log"].append(ev)
            for q in list(b["subs"]):
                q.put_nowait(ev)
            return
        chan, log, n = _keys(code)
        if keep:
            ev = {**ev, "id": int(await r.incr(n))}
        s = json.dumps(ev, ensure_ascii=False)
        async with r.pipeline(transaction=False) as p:
            if keep:
                p.rpush(log, s).ltrim(log, -KEEP, -1).expire(log, LOG_TTL)
            p.publish(chan, s)
            await p.execute()
    except Exception as e:  # noqa: BLE001
        logger.warning("watch publish failed: %s", e)


async def clear(code: str) -> None:
    """始め直した時: 前の回の結果を出さない（通し番号は続ける）。"""
    try:
        r = await _get_redis()
        if r is None:
            _box(code)["log"].clear()
        else:
            await r.delete(_keys(code)[1])
    except Exception as e:  # noqa: BLE001
        logger.warning("watch clear failed: %s", e)


def _newer(ev: dict, after: int) -> bool:
    return ev.get("id") is None or int(ev["id"]) > after


async def events(code: str, after: int = 0) -> AsyncIterator[Optional[dict]]:
    """after より後の覚えている分、その後は届いた分。HEARTBEAT 秒なにも無ければ None（繋がっているかの確かめ用）。
    先に聞き始めてから覚えている分を読むので、間に届いた分も落とさない（同じ番号は 1 回だけ出す）。"""
    r = await _get_redis()
    if r is None:
        b = _box(code)
        q: asyncio.Queue = asyncio.Queue()
        b["subs"].add(q)
        try:
            for ev in list(b["log"]):
                if _newer(ev, after):
                    after = ev["id"]
                    yield ev
            while True:
                try:
                    ev = await asyncio.wait_for(q.get(), HEARTBEAT)
                except asyncio.TimeoutError:
                    yield None
                    continue
                if _newer(ev, after):
                    after = ev.get("id") or after
                    yield ev
        finally:
            b["subs"].discard(q)
        return
    chan, log, _ = _keys(code)
    # 見る人が何人でも、process ごと・共有 URL ごとに Redis の接続は 1 本（_Fan が受けて配る）
    q = await _Fan.join(r, chan)
    try:
        for s in await r.lrange(log, 0, -1):
            ev = json.loads(s)
            if _newer(ev, after):
                after = ev["id"]
                yield ev
        while True:
            try:
                ev = await asyncio.wait_for(q.get(), HEARTBEAT)
            except asyncio.TimeoutError:
                yield None
                continue
            if _newer(ev, after):
                after = ev.get("id") or after
                yield ev
    finally:
        await _Fan.leave(chan, q)


class _Fan:
    """1 つのチャンネルを process の中で 1 本の pubsub で聞き、見る人ごとの Queue に配る。最後の人が抜けたら閉じる。"""
    _subs: dict = {}
    _tasks: dict = {}
    _lock = asyncio.Lock()

    @classmethod
    async def join(cls, r, chan: str) -> asyncio.Queue:
        q: asyncio.Queue = asyncio.Queue(maxsize=200)
        async with cls._lock:
            cls._subs.setdefault(chan, set()).add(q)
            if chan not in cls._tasks:
                ps = r.pubsub()
                await ps.subscribe(chan)  # 聞き始めてから覚えている分を読むので、間に届いた分も落とさない
                cls._tasks[chan] = (ps, asyncio.create_task(cls._pump(chan, ps)))
        return q

    @classmethod
    async def leave(cls, chan: str, q: asyncio.Queue) -> None:
        async with cls._lock:
            subs = cls._subs.get(chan)
            if subs is not None:
                subs.discard(q)
                if subs:
                    return
                cls._subs.pop(chan, None)
            ps, task = cls._tasks.pop(chan, (None, None))
        if task is not None:
            task.cancel()
        if ps is not None:
            try:
                await ps.reset()
            except Exception:
                pass

    @classmethod
    async def _pump(cls, chan: str, ps) -> None:
        while True:
            m = await ps.get_message(ignore_subscribe_messages=True, timeout=HEARTBEAT)
            if m is None:
                continue
            ev = json.loads(m["data"])
            for q in list(cls._subs.get(chan, ())):
                try:
                    q.put_nowait(ev)
                except asyncio.QueueFull:
                    pass  # 読むのが止まっている見る人には捨てる（繋ぎ直せば覚えている分が出る）
