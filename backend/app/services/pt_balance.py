"""メンバーの pt の残高（A-3、利用者 2026-11-22 21:36・21:39）。

残高 = 記録（listener_pt_entries）の pt の合計。ただし回したときの自動の消費（draw_id あり）は、
その引きを取り消している間（gacha_draws.voided_at）は数えない。消費は残高を 0 にする所で止め、足りない分を返す。
"""
import re
import unicodedata
from datetime import datetime
from typing import Dict, Iterable, Optional, Tuple

from sqlalchemy import delete, func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.gacha import GachaDraw
from app.models.listener import Listener, ListenerPtEntry


async def lock(db: AsyncSession, lid: int) -> None:
    """残高を読む前に listeners の行を固める（同時の消費で同じ残高を二重に引かない）。"""
    await db.execute(select(Listener.id).where(Listener.id == lid).with_for_update())


def counted():
    """残高に数える記録（GachaDraw を外部結合した上で）。"""
    return or_(ListenerPtEntry.draw_id.is_(None), GachaDraw.voided_at.is_(None))


async def delete_voided_draw_entries(db: AsyncSession, gacha_set_ids: Iterable[int]) -> None:
    """ガチャの引きを消す前に、取り消した引き（voided_at あり）に付いた消費の記録を消す（#561）。
    残すと引きが消えた後に数え直され、取り消しで戻した残高がまた減る。取り消していない引きの消費は残す。"""
    ids = list(gacha_set_ids)
    if not ids:
        return
    voided = select(GachaDraw.id).where(GachaDraw.gacha_set_id.in_(ids), GachaDraw.voided_at.isnot(None))
    await db.execute(delete(ListenerPtEntry).where(ListenerPtEntry.draw_id.in_(voided)))


async def balances(db: AsyncSession, lids: Iterable[int], *, exclude_entry: Optional[int] = None) -> Dict[int, int]:
    ids = list(lids)
    if not ids:
        return {}
    q = (select(ListenerPtEntry.listener_id, func.coalesce(func.sum(ListenerPtEntry.pt), 0))
         .outerjoin(GachaDraw, GachaDraw.id == ListenerPtEntry.draw_id)
         .where(ListenerPtEntry.listener_id.in_(ids), counted()).group_by(ListenerPtEntry.listener_id))
    if exclude_entry is not None:
        q = q.where(ListenerPtEntry.id != exclude_entry)
    got = {int(k): int(v) for k, v in (await db.execute(q)).all()}
    return {i: got.get(i, 0) for i in ids}


async def balance(db: AsyncSession, lid: int, *, exclude_entry: Optional[int] = None) -> int:
    return (await balances(db, [lid], exclude_entry=exclude_entry))[lid]


async def consume(db: AsyncSession, lid: int, owner_id: int, want: int, *, at: datetime, memo: Optional[str],
                  draw_id: Optional[int] = None) -> Tuple[Optional[ListenerPtEntry], int]:
    """want pt（正の数）を残高から消費する。残高までしか記録しない。戻り値は（記録、足りない分）。"""
    await lock(db, lid)
    used = min(want, max(await balance(db, lid), 0))
    if used <= 0:
        return None, want
    e = ListenerPtEntry(listener_id=lid, owner_id=owner_id, occurred_at=at, pt=-used, memo=memo, draw_id=draw_id)
    db.add(e)
    await db.flush()
    return e, want - used


_LINE = re.compile(r"^(.*\S)\s+([+-]?[\d,]+)\s*(?:pt)?$", re.IGNORECASE)


def parse_line(raw: str) -> Optional[Tuple[str, int]]:
    """まとめて登録の 1 行「名前 pt」（区切りは空白・タブ、全角の数字・符号・カンマも読む）。読めなければ None。"""
    s = unicodedata.normalize("NFKC", raw).replace("−", "-").strip()
    m = _LINE.match(s)
    if not m:
        return None
    digits = m.group(2).replace(",", "")
    if not re.fullmatch(r"[+-]?\d+", digits):
        return None
    n = int(digits)
    return (m.group(1), n) if n != 0 and abs(n) <= 10_000_000 else None
