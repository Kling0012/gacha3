"""履歴から直す（A-1、2026-11-22）: 1 回の引きの取り消し・戻す・個数の修正・譲渡・変換・再送信。

単位は「1 回の引き」。参照は d<引きの id>（引きの行がある物）か r<行の id>（引きの無い古い 1 行）。
- 古い形の引きを直すときは、古い 1 連 1 行に印（voided_at）を付けて残し、直した後の中身を新しい形（seq）で持つ。
  古い行は消さない。r<行> は新しい引き（kind="fix"、時刻は元の行のまま）にする。
- 取り消しは消さずに引きに印（voided_at）。集計・受け取り・天井・引切・pt は roll_store.lines が印の物を数えないので戻る。
  在庫は戻す。戻す（取り消しの取り消し）もできる（在庫が足りなければ止める）。
- どの操作も gacha_draw_logs に誰がいつ何をしたかを残す。
"""
from __future__ import annotations

from collections import Counter
from datetime import datetime, timezone
from typing import Dict, List, Optional, Tuple, Union

from fastapi import HTTPException, status
from sqlalchemy import and_, case, delete, func, or_, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.distribution import Distribution, DistributionBonusUse
from app.models.file import File
from app.models.listener import ListenerPtEntry
from app.models.gacha import (DeferredPityGrant, GachaDraw, GachaDrawItem, GachaDrawLog, GachaPityGrant, GachaPrize,
                               GachaRoll, GachaSet)
from app.models.target import Target
from app.services import roll_store

ACTIONS = {"void", "restore", "adjust", "transfer", "convert", "resend"}


def _bad(msg: str, code: int = status.HTTP_400_BAD_REQUEST):
    raise HTTPException(status_code=code, detail=msg)


async def _set_of(db: AsyncSession, pid: int, gacha_set_id: int) -> GachaSet:
    gs = await db.get(GachaSet, gacha_set_id)
    if gs is None or gs.project_id != pid:
        _bad("記録が見つかりません", status.HTTP_404_NOT_FOUND)
    return gs


async def resolve(db: AsyncSession, pid: int, ref: str) -> Tuple[Optional[GachaDraw], Optional[GachaRoll], GachaSet]:
    """参照から引き（か引きの無い古い 1 行）を探す。イベントの物でなければ 404。"""
    try:
        kind, n = ref[0], int(ref[1:])
    except (ValueError, IndexError):
        _bad("記録が見つかりません", status.HTTP_404_NOT_FOUND)
    if kind == "d":
        d = await db.get(GachaDraw, n)
        if d is None:
            _bad("記録が見つかりません", status.HTTP_404_NOT_FOUND)
        return d, None, await _set_of(db, pid, d.gacha_set_id)
    if kind == "r":
        r = await db.get(GachaRoll, n)
        if r is None or r.voided_at is not None:
            _bad("記録が見つかりません", status.HTTP_404_NOT_FOUND)
        if r.draw_id is not None:
            d = await db.get(GachaDraw, r.draw_id)
            return d, None, await _set_of(db, pid, d.gacha_set_id)
        return None, r, await _set_of(db, pid, r.gacha_set_id)
    _bad("記録が見つかりません", status.HTTP_404_NOT_FOUND)


async def current_rolls(db: AsyncSession, draw: Optional[GachaDraw], roll: Optional[GachaRoll]) -> List[roll_store.RollView]:
    """今の中身（1 連ずつ、印の無い物）。"""
    if roll is not None:
        return [roll_store.from_legacy(roll)]
    if draw.seq is not None:
        return roll_store.expand(draw)
    rows = (await db.scalars(select(GachaRoll).where(GachaRoll.draw_id == draw.id, GachaRoll.voided_at.is_(None))
                             .order_by(GachaRoll.roll_number, GachaRoll.id))).all()
    return [roll_store.from_legacy(r) for r in rows]


async def to_compact(db: AsyncSession, draw: Optional[GachaDraw], roll: Optional[GachaRoll]) -> GachaDraw:
    """直す前に新しい形へ: 古い 1 連 1 行に印を付けて残し、同じ中身を seq で持つ。新しい形ならそのまま。"""
    now = datetime.now(timezone.utc)
    if draw is not None and draw.seq is not None:
        return draw
    if roll is not None:
        rolls = [roll_store.from_legacy(roll)]
        draw = GachaDraw(gacha_set_id=roll.gacha_set_id, target_id=roll.target_id, kind="fix",
                         created_at=roll.rolled_at or now)
        db.add(draw)
        await db.flush()
        roll.voided_at = now
    else:
        rolls = await current_rolls(db, draw, None)
        await db.execute(update(GachaRoll).where(GachaRoll.draw_id == draw.id, GachaRoll.voided_at.is_(None)).values(voided_at=now))
        if draw.created_at is None:
            draw.created_at = rolls[0].rolled_at if rolls and rolls[0].rolled_at else now
    await _rewrite(db, draw, [_as_dict(r) for r in rolls])
    return draw


def _as_dict(r: roll_store.RollView) -> dict:
    return dict(gacha_prize_id=r.gacha_prize_id, roll_number=r.roll_number, is_pity=r.is_pity,
                is_free_draw=r.is_free_draw, is_comp=r.is_comp, is_swap=r.is_swap, pt_spent=r.pt_spent)


async def _rewrite(db: AsyncSession, draw: GachaDraw, rolls: List[dict]) -> None:
    """引きの中身を書き直す（seq と個数の行）。空になっても引きの行は残す。"""
    await db.execute(delete(GachaDrawItem).where(GachaDrawItem.draw_id == draw.id))
    if rolls:
        await roll_store.write_draw(db, gacha_set_id=draw.gacha_set_id, target_id=draw.target_id, rolls=rolls, draw=draw)
    else:
        draw.seq = {"v": 1, "p": [], "i": []}
        draw.first_roll, draw.roll_count, draw.pt_total = draw.first_roll or 1, 0, 0


def _drop_from_back(rolls: List[dict], prize_id: int, n: int) -> Tuple[List[dict], List[dict]]:
    """prize_id の行を後ろから n 個外し、(残った行, 外した行) を返す。
    外した行の pt は残った最初の行へ移す（pt は回の 1 行目にある、#490）。"""
    out, dropped, moved_pt = [], [], 0
    for r in reversed(rolls):
        if n and r["gacha_prize_id"] == prize_id:
            n -= 1
            moved_pt += int(r.get("pt_spent") or 0)
            dropped.append(r)
            continue
        out.append(r)
    out.reverse()
    dropped.reverse()
    if moved_pt:
        if not out:
            _bad("pt を使った記録の景品をすべて外すことはできません。記録ごと取り消すか、引きごと移してください")
        out[0] = {**out[0], "pt_spent": int(out[0].get("pt_spent") or 0) + moved_pt}
    return out, dropped


async def _move_links(db: AsyncSession, draw: GachaDraw, to: Target) -> None:
    """引きごと移す時、その引きに付いた配ポスの使用・残高の消費・天井の権利も移す先へ付け替える（#510）。
    付け替えられない時は何も変えずに断る。"""
    if await db.scalar(select(DistributionBonusUse.id).where(DistributionBonusUse.draw_id == draw.id).limit(1)):
        # 取り込みの開始値で使った人も（引く時と同じ確かめ、#576）
        if await db.scalar(select(DistributionBonusUse.id).where(
                DistributionBonusUse.gacha_set_id == draw.gacha_set_id, DistributionBonusUse.target_id == to.id).limit(1)) \
                or (await roll_store.tally(db, draw.gacha_set_id, to.id)).haipos_used:
            _bad("移す先のメンバーはこのガチャの配ポスの特典をもう使っているので、配ポスを使ったこの引きは移せません",
                 status.HTTP_409_CONFLICT)
    # 在庫切れの持ち越しは (ガチャ, メンバー, 景品) で 1 行だけ。移す先に同じ景品の行があれば移せない（#559）
    deferred_prize_ids = (await db.scalars(select(DeferredPityGrant.gacha_prize_id).where(
        DeferredPityGrant.draw_id == draw.id))).all()
    if deferred_prize_ids and await db.scalar(select(DeferredPityGrant.id).where(
            DeferredPityGrant.gacha_set_id == draw.gacha_set_id, DeferredPityGrant.target_id == to.id,
            DeferredPityGrant.gacha_prize_id.in_(deferred_prize_ids)).limit(1)):
        _bad("移す先のメンバーにも在庫切れで持ち越している同じ天井の景品があるので、持ち越しの付いたこの引きは移せません",
             status.HTTP_409_CONFLICT)
    paid_by_balance = await db.scalar(select(ListenerPtEntry.id).where(ListenerPtEntry.draw_id == draw.id).limit(1))
    if paid_by_balance and to.listener_id is None:
        _bad("移す先のメンバーに pt の残高が無いので、残高を使ったこの引きは移せません")
    await db.execute(update(DistributionBonusUse).where(DistributionBonusUse.draw_id == draw.id).values(target_id=to.id))
    if paid_by_balance:
        await db.execute(update(ListenerPtEntry).where(ListenerPtEntry.draw_id == draw.id).values(listener_id=to.listener_id))
    for grant in (GachaPityGrant, DeferredPityGrant):
        await db.execute(update(grant).where(grant.draw_id == draw.id).values(target_id=to.id))


async def _stock(db: AsyncSession, prize_ids: Counter, sign: int) -> None:
    """在庫を動かす。sign=+1 は戻す、-1 は使う（足りなければ止める）。無制限（NULL）は動かさない。"""
    if not prize_ids:
        return
    prizes = {p.id: p for p in (await db.scalars(select(GachaPrize).where(GachaPrize.id.in_(list(prize_ids))))).all()}
    by_file: Counter = Counter()
    for pid_, n in prize_ids.items():
        p = prizes.get(pid_)
        if p and not p.is_lose and p.file_id:
            by_file[p.file_id] += n
    if not by_file:
        return
    files = {f.id: f for f in (await db.scalars(select(File).where(File.id.in_(list(by_file))).with_for_update())).all()}
    for fid, n in by_file.items():
        f = files.get(fid)
        if f is None or f.stock_quantity is None:
            continue
        if sign < 0 and f.stock_quantity < n:
            _bad(f"「{f.original_name}」の在庫が足りません（残り {f.stock_quantity}）", status.HTTP_409_CONFLICT)
        f.stock_quantity += sign * n


async def _resync_distribution(db: AsyncSession, project_id: int, target_id: int) -> None:
    """受け取りの配布（Distribution.file_ids）を今の記録から作り直す。"""
    L = roll_store.lines(cols=("target_id", "gacha_prize_id"))
    fids = sorted(set((await db.execute(
        select(GachaPrize.file_id).join(L, L.c.gacha_prize_id == GachaPrize.id)
        .where(L.c.target_id == target_id, GachaPrize.is_lose == False, GachaPrize.file_id.isnot(None))  # noqa: E712
    )).scalars().all()))
    d = await db.scalar(select(Distribution).where(Distribution.target_id == target_id, Distribution.project_id == project_id))
    if d is not None:
        d.file_ids = fids


async def _log(db: AsyncSession, pid: int, user_id: int, action: str, draw: Optional[GachaDraw], detail: dict,
               target_id: Optional[int] = None) -> None:
    db.add(GachaDrawLog(project_id=pid, draw_id=draw.id if draw is not None else None,
                        target_id=target_id if target_id is not None else (draw.target_id if draw is not None else None),
                        action=action, detail=detail, user_id=user_id))


async def _exhaust_check(db: AsyncSession, gs: GachaSet, target_id: int, prize_id: int, draw: GachaDraw) -> None:
    """引切型: その景品がもう出ているなら足せない（この引きの中の分は除く）。取り込みの開始値で出た分も（#228）。"""
    if not gs.is_exhaustible:
        return
    start = await roll_store.tally(db, gs.id, target_id, everyone=not gs.is_exhaustible_target)
    L = roll_store.lines(cols=("gacha_set_id", "target_id", "gacha_prize_id", "draw_id"))
    q = select(L.c.gacha_prize_id).where(L.c.gacha_set_id == gs.id, L.c.gacha_prize_id == prize_id,
                                         (L.c.draw_id != draw.id) | L.c.draw_id.is_(None))
    if gs.is_exhaustible_target:
        q = q.where(L.c.target_id == target_id)
    if prize_id in start.prizes or (await db.execute(q.limit(1))).first() is not None:
        _bad("引切型なので、この景品はもう出ています", status.HTTP_409_CONFLICT)


def _counts(rolls) -> Counter:
    return Counter(r["gacha_prize_id"] if isinstance(r, dict) else r.gacha_prize_id for r in rolls)


async def _prize_in_set(db: AsyncSession, gs: GachaSet, prize_id: int) -> GachaPrize:
    p = await db.get(GachaPrize, prize_id)
    if p is None or p.gacha_set_id != gs.id:
        _bad("このガチャの景品ではありません")
    return p


async def _unlink_grants(db: AsyncSession, draw: GachaDraw) -> dict:
    """取り消す引きが作った配ポスの使用を消し、まだ使っていない天井の権利を voided にする（#445）。
    この引きで渡した「好きな物と交換」の権利は交換待ちに戻す（選び直せる、#573）。
    この引きで渡した在庫切れの持ち越しは「まだ渡していない」に戻す（また渡せる、#604）。"""
    haipos = (await db.execute(delete(DistributionBonusUse).where(DistributionBonusUse.draw_id == draw.id))).rowcount or 0
    choice = (await db.execute(update(GachaPityGrant).where(
        GachaPityGrant.draw_id == draw.id, GachaPityGrant.status == "pending").values(status="voided"))).rowcount or 0
    deferred = (await db.execute(update(DeferredPityGrant).where(
        DeferredPityGrant.draw_id == draw.id, DeferredPityGrant.status == "pending").values(status="voided"))).rowcount or 0
    reopened_choice = list((await db.scalars(select(GachaPityGrant.id).where(
        GachaPityGrant.granted_draw_id == draw.id, GachaPityGrant.status == "granted"))).all())
    if reopened_choice:
        await db.execute(update(GachaPityGrant).where(GachaPityGrant.id.in_(reopened_choice)).values(
            status="pending", granted_at=None, granted_draw_id=None))
    reopened_deferred = list((await db.scalars(select(DeferredPityGrant.id).where(
        DeferredPityGrant.granted_draw_id == draw.id, DeferredPityGrant.status == "granted"))).all())
    if reopened_deferred:
        await db.execute(update(DeferredPityGrant).where(DeferredPityGrant.id.in_(reopened_deferred)).values(
            status="pending", granted_at=None, granted_draw_id=None))
    return {"haipos": haipos > 0, "choice_grants": choice, "deferred_grants": deferred,
            "reopened_choice_grants": reopened_choice, "reopened_deferred_grants": reopened_deferred}


async def _relink_grants(db: AsyncSession, draw: GachaDraw, haipos: bool,
                         reopened: List[Union[GachaPityGrant, DeferredPityGrant]]) -> None:
    """戻す引きの配ポスの使用と天井の権利を元に戻す（#445）。交換待ちに戻した権利（#573）と、
    「まだ渡していない」に戻した持ち越し（#604）はまた「渡した」にする。"""
    if haipos:
        db.add(DistributionBonusUse(gacha_set_id=draw.gacha_set_id, target_id=draw.target_id, draw_id=draw.id))
    await db.execute(update(GachaPityGrant).where(
        GachaPityGrant.draw_id == draw.id, GachaPityGrant.status == "voided").values(status="pending"))
    await db.execute(update(DeferredPityGrant).where(
        DeferredPityGrant.draw_id == draw.id, DeferredPityGrant.status == "voided").values(status="pending"))
    now = datetime.now(timezone.utc)
    for g in reopened:
        g.status, g.granted_at, g.granted_draw_id = "granted", now, draw.id


async def _void_detail(db: AsyncSession, draw: GachaDraw) -> dict:
    """最後の取り消しの記録の detail。"""
    detail = await db.scalar(select(GachaDrawLog.detail).where(
        GachaDrawLog.draw_id == draw.id, GachaDrawLog.action == "void").order_by(GachaDrawLog.id.desc()).limit(1))
    return detail or {}


async def _reopened_choice_grants(db: AsyncSession, detail: dict) -> List[GachaPityGrant]:
    """最後の取り消しで交換待ちに戻した権利（#573）。取り消した後に同じ権利で別の景品を選んでいたら戻せない。"""
    ids = detail.get("reopened_choice_grants") or []
    grants = list((await db.scalars(select(GachaPityGrant).where(GachaPityGrant.id.in_(ids)))).all()) if ids else []
    if any(g.status == "granted" for g in grants):
        _bad("取り消した後に、この景品を渡した交換の権利で別の景品を選んでいるので戻せません", status.HTTP_409_CONFLICT)
    return grants


def _one_time_pities(gs: GachaSet) -> List[Tuple[str, str, int]]:
    """1 回きりの天井: (名前, 数え方 "n"（連数）か "pt", しきい値)。残り全部確定・累計◯連・累計◯pt。"""
    if not gs.pity_enabled:
        return []
    out = []
    if gs.pity_count:
        out.append(("残り全部確定", "n", int(gs.pity_count)))
    for rule in gs.pity_rules or []:
        if rule.get("type") == "total_count" and (rule.get("total_count") or rule.get("n")):
            n = int(rule.get("total_count") or rule.get("n"))
            out.append((f"累計 {n} 連", "n", n))
        elif rule.get("type") == "total_pt" and rule.get("n"):
            out.append((f"累計 {int(rule['n'])} pt", "pt", int(rule["n"])))
    return out


async def _one_time_pity_conflict(db: AsyncSession, gs: GachaSet, draw: GachaDraw) -> Optional[str]:
    """戻す引きが 1 回きりの天井を出していて、取り消した後に同じ天井を別の引きがもう一度出しているなら、その天井の名前（#570）。
    引いた時の累計は、その時に取り消していなかった引き（取り消しの印がその時より後か、無い物）と取り込みの開始値で数える。"""
    thresholds = _one_time_pities(gs)
    if not thresholds or draw.voided_at is None:
        return None
    L = roll_store.lines(include_voided=True, cols=("gacha_set_id", "target_id", "draw_id", "rolled_at", "paid",
                                                    "is_pity", "is_free_draw", "is_comp", "in_cum", "pt_spent"))
    counted = L.c.paid == True  # noqa: E712（count_paid と同じ数え方）
    if gs.pity_counts_free:
        counted = or_(counted, and_(L.c.is_free_draw == True, L.c.is_comp == False, L.c.in_cum == True))  # noqa: E712
    at = case((L.c.draw_id.is_(None), L.c.rolled_at), else_=None)
    rows = (await db.execute(
        select(L.c.draw_id, at, func.coalesce(func.sum(case((counted, L.c.n), else_=0)), 0),
               func.coalesce(func.sum(L.c.pt_spent), 0), func.max(case((L.c.is_pity == True, 1), else_=0)))  # noqa: E712
        .where(L.c.gacha_set_id == gs.id, L.c.target_id == draw.target_id).group_by(L.c.draw_id, at))).all()
    draw_ids = [r[0] for r in rows if r[0] is not None]
    meta = {d.id: d for d in (await db.scalars(select(GachaDraw).where(GachaDraw.id.in_(draw_ids)))).all()} if draw_ids else {}
    granted = set()
    for grant in (GachaPityGrant, DeferredPityGrant):
        if draw_ids:
            granted |= set((await db.scalars(select(grant.draw_id).where(grant.draw_id.in_(draw_ids)))).all())
    far = datetime.min.replace(tzinfo=timezone.utc)

    def aware(dt):
        return far if dt is None else (dt if dt.tzinfo else dt.replace(tzinfo=timezone.utc))
    entries = []
    for did, legacy_at, n, pt, pity in rows:
        d = meta.get(did)
        entries.append(dict(
            id=did, key=(aware(d.created_at if d is not None else legacy_at), 1 if did is not None else 0, did or 0),
            voided_at=aware(d.voided_at) if d is not None and d.voided_at is not None else None, n=int(n), pt=int(pt),
            gave=bool(pity) or did in granted))
    start = await roll_store.tally(db, gs.id, draw.target_id)

    def before(e) -> dict:
        t = e["key"][0]
        act = [o for o in entries if o["key"] < e["key"] and (o["voided_at"] is None or o["voided_at"] > t)]
        return {"n": start.paid_rolls + sum(o["n"] for o in act), "pt": start.pt_spent + sum(o["pt"] for o in act)}

    mine = next((e for e in entries if e["id"] == draw.id), None)
    if mine is None or not mine["gave"]:
        return None
    voided_at = aware(draw.voided_at)
    later = [e for e in entries if e["id"] != draw.id and e["voided_at"] is None and e["gave"] and e["key"][0] > voided_at]
    b = before(mine)
    for label, unit, n in thresholds:
        if not b[unit] < n <= b[unit] + mine[unit]:
            continue
        for e in later:
            eb = before(e)
            if eb[unit] < n <= eb[unit] + e[unit]:
                return label
    return None


async def _reopened_deferred_grants(db: AsyncSession, detail: dict) -> List[DeferredPityGrant]:
    """最後の取り消しで「まだ渡していない」に戻した持ち越し（#604）。取り消した後にもう一度渡していたら戻せない。"""
    ids = detail.get("reopened_deferred_grants") or []
    grants = list((await db.scalars(select(DeferredPityGrant).where(DeferredPityGrant.id.in_(ids)))).all()) if ids else []
    if any(g.status == "granted" for g in grants):
        _bad("取り消した後に、持ち越していた天井の景品をもう一度渡しているので戻せません", status.HTTP_409_CONFLICT)
    return grants


# ---- 操作 ----

async def void(db: AsyncSession, pid: int, ref: str, user_id: int) -> GachaDraw:
    draw, roll, gs = await resolve(db, pid, ref)
    if draw is not None and draw.voided_at is not None:
        _bad("もう取り消してあります", status.HTTP_409_CONFLICT)
    draw = await to_compact(db, draw, roll)
    rolls = roll_store.expand(draw)
    await _stock(db, _counts(rolls), +1)
    draw.voided_at = datetime.now(timezone.utc)
    draw.voided_by = user_id
    unlinked = await _unlink_grants(db, draw)
    await _log(db, pid, user_id, "void", draw, {"rolls": len(rolls), "pt": draw.pt_total or 0, **unlinked})
    await db.flush()
    await _resync_distribution(db, pid, draw.target_id)
    return draw


async def restore(db: AsyncSession, pid: int, ref: str, user_id: int) -> GachaDraw:
    draw, roll, gs = await resolve(db, pid, ref)
    if draw is None or draw.voided_at is None:
        _bad("取り消していない記録です", status.HTTP_409_CONFLICT)
    rolls = roll_store.expand(draw)
    if gs.is_exhaustible:
        for p in set(r.gacha_prize_id for r in rolls):
            await _exhaust_check(db, gs, draw.target_id, p, draw)
    label = await _one_time_pity_conflict(db, gs, draw)
    if label is not None:
        _bad(f"取り消した後にこの人が 1 回きりの天井「{label}」をもう一度受け取っているので戻せません", status.HTTP_409_CONFLICT)
    voided = await _void_detail(db, draw)
    haipos = bool(voided.get("haipos"))
    reopened = await _reopened_choice_grants(db, voided)
    reopened += await _reopened_deferred_grants(db, voided)
    if haipos and await db.scalar(select(DistributionBonusUse.id).where(
            DistributionBonusUse.gacha_set_id == draw.gacha_set_id, DistributionBonusUse.target_id == draw.target_id)):
        # 取り消した後に配ポスの特典を使い直している（1 人 1 回、#120）
        _bad("取り消した後にこの人が配ポスの特典を使い直しているので戻せません", status.HTTP_409_CONFLICT)
    await _stock(db, _counts(rolls), -1)
    draw.voided_at = None
    draw.voided_by = None
    await _relink_grants(db, draw, haipos, reopened)
    await _log(db, pid, user_id, "restore", draw, {"rolls": len(rolls)})
    await db.flush()
    await _resync_distribution(db, pid, draw.target_id)
    return draw


async def adjust(db: AsyncSession, pid: int, ref: str, user_id: int, prize_id: int, count: int) -> GachaDraw:
    """景品の個数を count にする（減らすときは後ろから、増やすときは後ろに足す。足した分は値段 0・天井でない）。
    回の景品が 0 個になる直し方は断る（記録ごと取り消してもらう、#582）。"""
    if count < 0:
        _bad("個数は 0 以上にしてください")
    draw, roll, gs = await resolve(db, pid, ref)
    if draw is not None and draw.voided_at is not None:
        _bad("取り消した記録は直せません。先に戻してください", status.HTTP_409_CONFLICT)
    await _prize_in_set(db, gs, prize_id)
    draw = await to_compact(db, draw, roll)
    rolls = [_as_dict(r) for r in roll_store.expand(draw)]
    have = sum(1 for r in rolls if r["gacha_prize_id"] == prize_id)
    if count == have:
        return draw
    if count < have:
        if len(rolls) - (have - count) == 0:
            # 中身の無い回を残さない（メンバーを指したまま「引いていない」扱いになる、#582）
            _bad("この回の景品が 0 個になるので直せません。記録ごと取り消すときは「取り消す」を使ってください。")
        rolls, _ = _drop_from_back(rolls, prize_id, have - count)
        await _stock(db, Counter({prize_id: have - count}), +1)
    else:
        await _exhaust_check(db, gs, draw.target_id, prize_id, draw)
        if gs.is_exhaustible and count > 1:
            _bad("引切型では同じ景品は 1 個までです")
        await _stock(db, Counter({prize_id: count - have}), -1)
        nxt = await roll_store.max_roll_number(db, gs.id, draw.target_id)
        for k in range(count - have):
            rolls.append(dict(gacha_prize_id=prize_id, roll_number=nxt + 1 + k, is_pity=False, is_free_draw=False, is_comp=False, pt_spent=0))
    await _rewrite(db, draw, rolls)
    await _log(db, pid, user_id, "adjust", draw, {"prize_id": prize_id, "from": have, "to": count})
    await db.flush()
    await _resync_distribution(db, pid, draw.target_id)
    return draw


async def transfer(db: AsyncSession, pid: int, ref: str, user_id: int, to_target_id: int,
                   prize_id: Optional[int] = None, count: Optional[int] = None) -> GachaDraw:
    """別のメンバーへ移す。景品を指定しなければ引きごと（pt も一緒に）、指定すればその個数だけ（pt は元のまま）。"""
    draw, roll, gs = await resolve(db, pid, ref)
    if draw is not None and draw.voided_at is not None:
        _bad("取り消した記録は直せません。先に戻してください", status.HTTP_409_CONFLICT)
    to = await db.get(Target, to_target_id)
    if to is None or to.project_id != pid:
        _bad("移す先のメンバーが見つかりません", status.HTTP_404_NOT_FOUND)
    if to.is_archived:
        _bad("アーカイブしたメンバーには移せません")
    draw = await to_compact(db, draw, roll)
    src = draw.target_id
    if to.id == src:
        _bad("同じメンバーです")
    rolls = [_as_dict(r) for r in roll_store.expand(draw)]
    if prize_id is None:
        for p in set(r["gacha_prize_id"] for r in rolls):
            await _exhaust_check(db, gs, to.id, p, draw)
        await _move_links(db, draw, to)
        nxt = await roll_store.max_roll_number(db, gs.id, to.id)
        for k, r in enumerate(rolls):
            r["roll_number"] = nxt + 1 + k
        draw.target_id = to.id
        await _rewrite(db, draw, rolls)
        moved = draw
        detail = {"from_target_id": src, "to_target_id": to.id, "rolls": len(rolls)}
    else:
        n = int(count or 0)
        have = sum(1 for r in rolls if r["gacha_prize_id"] == prize_id)
        if n < 1 or n > have:
            _bad(f"移せる個数は 1〜{have} です")
        await _exhaust_check(db, gs, to.id, prize_id, draw)
        kept, dropped = _drop_from_back(rolls, prize_id, n)
        await _rewrite(db, draw, kept)
        nxt = await roll_store.max_roll_number(db, gs.id, to.id)
        # 天井のおまけ・配ポス・コンプの印はそのまま持って行く（有料の 1 回として数え直さない、#511）
        moved = await roll_store.write_draw(db, gacha_set_id=gs.id, target_id=to.id, kind="transfer", created_at=draw.created_at,
                                            rolls=[dict(gacha_prize_id=prize_id, roll_number=nxt + 1 + k, is_pity=r["is_pity"],
                                                        is_free_draw=r["is_free_draw"], is_comp=r["is_comp"],
                                                        is_swap=r.get("is_swap", False), pt_spent=0)
                                                   for k, r in enumerate(dropped)])
        detail = {"from_target_id": src, "to_target_id": to.id, "prize_id": prize_id, "count": n, "new_draw_id": moved.id}
    await _log(db, pid, user_id, "transfer", draw, detail, target_id=src)
    await db.flush()
    await _resync_distribution(db, pid, src)
    from app.services.gacha_engine import sync_target_distribution  # noqa: F401（受け取りの配布は作り直しで合わせる）
    await _ensure_distribution(db, pid, to.id, gs.id)
    await _resync_distribution(db, pid, to.id)
    return draw


async def _ensure_distribution(db: AsyncSession, pid: int, target_id: int, gacha_set_id: int) -> None:
    d = await db.scalar(select(Distribution).where(Distribution.target_id == target_id, Distribution.project_id == pid))
    if d is None:
        import secrets
        db.add(Distribution(project_id=pid, target_id=target_id, gacha_set_id=gacha_set_id,
                            download_token=secrets.token_urlsafe(32), file_ids=[]))
        await db.flush()


async def convert(db: AsyncSession, pid: int, ref: str, user_id: int, from_prize_id: int, to_prize_id: int, count: int) -> GachaDraw:
    """景品を別の景品に替える（後ろから count 個）。在庫は替えた分だけ動く。"""
    draw, roll, gs = await resolve(db, pid, ref)
    if draw is not None and draw.voided_at is not None:
        _bad("取り消した記録は直せません。先に戻してください", status.HTTP_409_CONFLICT)
    if from_prize_id == to_prize_id:
        _bad("同じ景品です")
    src = await _prize_in_set(db, gs, from_prize_id)
    dst = await _prize_in_set(db, gs, to_prize_id)
    draw = await to_compact(db, draw, roll)
    rolls = [_as_dict(r) for r in roll_store.expand(draw)]
    have = sum(1 for r in rolls if r["gacha_prize_id"] == from_prize_id)
    if count < 1 or count > have:
        _bad(f"替えられる個数は 1〜{have} です")
    await _exhaust_check(db, gs, draw.target_id, to_prize_id, draw)
    if gs.is_exhaustible and count > 1:
        _bad("引切型では同じ景品は 1 個までです")
    if gs.is_exhaustible and any(r["gacha_prize_id"] == to_prize_id for r in rolls):
        # _exhaust_check はこの回の行を外して数えるので、この回の中にもうある分はここで見る（#534）
        _bad("引切型なので、この景品はこの回にもう出ています", status.HTTP_409_CONFLICT)
    # 同じファイルの景品どうしなら在庫は差し引き 0 なので動かさない（在庫 0 でも断らない、#571）
    if not (src.file_id and src.file_id == dst.file_id and not src.is_lose and not dst.is_lose):
        await _stock(db, Counter({to_prize_id: count}), -1)
        await _stock(db, Counter({from_prize_id: count}), +1)
    left = count
    for r in reversed(rolls):
        if left and r["gacha_prize_id"] == from_prize_id:
            r["gacha_prize_id"] = to_prize_id
            left -= 1
    await _rewrite(db, draw, rolls)
    await _log(db, pid, user_id, "convert", draw, {"from_prize_id": from_prize_id, "to_prize_id": to_prize_id, "count": count})
    await db.flush()
    await _resync_distribution(db, pid, draw.target_id)
    return draw


async def detail(db: AsyncSession, pid: int, ref: str) -> dict:
    """1 回の引きの中身（景品ごとの個数）と操作の記録。"""
    from sqlalchemy.orm import selectinload
    from app.models.user import User
    draw, roll, gs = await resolve(db, pid, ref)
    rolls = roll_store.expand(draw) if draw is not None and draw.seq is not None else await current_rolls(db, draw, roll)
    tid = draw.target_id if draw is not None else roll.target_id
    t = await db.get(Target, tid)
    prizes = {p.id: p for p in (await db.scalars(select(GachaPrize).options(selectinload(GachaPrize.tag)).where(GachaPrize.gacha_set_id == gs.id))).all()}
    c, pity = Counter(), Counter()
    order: List[int] = []
    for r in rolls:
        if r.gacha_prize_id not in c:
            order.append(r.gacha_prize_id)
        c[r.gacha_prize_id] += 1
        if r.is_pity:
            pity[r.gacha_prize_id] += 1
    items = []
    for p_id in order:
        p = prizes.get(p_id)
        items.append({"prize_id": p_id, "prize_name": p.name if p else None, "is_lose": bool(p and p.is_lose),
                      "tag": {"name": p.tag.name, "color": p.tag.color, "sort_order": p.tag.sort_order} if p and p.tag else None,
                      "count": c[p_id], "pity_count": pity[p_id]})
    logs = []
    if draw is not None:
        rows = (await db.execute(select(GachaDrawLog, User.username).outerjoin(User, User.id == GachaDrawLog.user_id)
                                 .where(GachaDrawLog.draw_id == draw.id).order_by(GachaDrawLog.id))).all()
        logs = [{"action": g.action, "detail": g.detail, "by": name, "at": g.created_at.isoformat() if g.created_at else None} for g, name in rows]
    from app.services import discord_bot
    can_resend = False
    if discord_bot.enabled() and t is not None and t.listener_id:
        from app.models.project import Project
        from app.models.user import User
        from app.services import discord_guilds
        p = await db.get(Project, t.project_id)
        u = await db.get(User, p.created_by) if p is not None else None
        gid = await discord_guilds.send_guild(db, p, u) if u is not None else None
        can_resend = await discord_guilds.channel_of(db, t.listener_id, gid) is not None
    at = draw.created_at if draw is not None else roll.rolled_at
    return {
        "ref": f"d{draw.id}" if draw is not None else f"r{roll.id}",
        "gacha_set_id": gs.id, "gacha_set_name": gs.name, "draw_mode": gs.draw_mode,
        "target_id": tid, "target_name": (t.archived_name if t and t.is_archived and t.archived_name else t.name) if t else None,
        "at": at.isoformat() if at else None,
        "kind": draw.kind if draw is not None else None,
        "voided": bool(draw is not None and draw.voided_at is not None),
        "rolls": len(rolls), "pt_spent": sum(r.pt_spent for r in rolls),
        "items": items,
        "prizes": [{"id": p.id, "name": p.name, "is_lose": p.is_lose} for p in sorted(prizes.values(), key=lambda x: -(x.weight or 0))],
        "logs": logs,
        "can_resend": can_resend,
    }


async def new_prize_ids(db: AsyncSession, pid: int, ref: str) -> set:
    """この引きの時点で初めて持った景品（再送信の #385）。今ある記録（取り消しは除く）のこの引きより前と、取り込みの開始値が持っていた物。
    回した時と同じくファイル単位（ファイルの無い景品は景品単位）。"""
    draw, roll, gs = await resolve(db, pid, ref)
    if draw is not None and draw.voided_at is not None:
        return set()
    tid = draw.target_id if draw is not None else roll.target_id
    target_rolls = await current_rolls(db, draw, roll)
    if not target_rolls:
        return set()

    is_compact = draw is not None and draw.seq is not None
    if is_compact:
        target_at = draw.created_at
        legacy_cond = or_(GachaRoll.rolled_at.is_(None), GachaRoll.rolled_at <= target_at)
        compact_cond = or_(
            GachaDraw.created_at < target_at,
            and_(GachaDraw.created_at == target_at, GachaDraw.id < draw.id),
        )
    else:
        far = datetime.min.replace(tzinfo=timezone.utc)
        target_rolls.sort(key=lambda r: (roll_store._aware(r.rolled_at) or far, (0, r.id, 0)))
        first_roll = target_rolls[0]
        target_at = first_roll.rolled_at
        if target_at is None:
            legacy_cond = and_(GachaRoll.rolled_at.is_(None), GachaRoll.id < first_roll.id)
            compact_cond = None
        else:
            legacy_cond = or_(
                GachaRoll.rolled_at.is_(None),
                GachaRoll.rolled_at < target_at,
                and_(GachaRoll.rolled_at == target_at, GachaRoll.id < first_roll.id),
            )
            compact_cond = GachaDraw.created_at < target_at

    prior_prize_ids = set(
        (await db.scalars(
            select(GachaRoll.gacha_prize_id).distinct().where(
                GachaRoll.gacha_set_id == gs.id,
                GachaRoll.target_id == tid,
                GachaRoll.voided_at.is_(None),
                legacy_cond,
            )
        )).all()
    )
    if compact_cond is not None:
        prior_prize_ids.update(
            (await db.scalars(
                select(GachaDrawItem.gacha_prize_id).distinct()
                .join(GachaDraw, GachaDrawItem.draw_id == GachaDraw.id)
                .where(
                    GachaDraw.gacha_set_id == gs.id,
                    GachaDraw.target_id == tid,
                    GachaDraw.seq.isnot(None),
                    GachaDraw.voided_at.is_(None),
                    GachaDrawItem.count > 0,
                    compact_cond,
                )
            )).all()
        )

    keys = {p.id: p.file_id or f"p{p.id}" for p in (await db.scalars(
        select(GachaPrize).where(GachaPrize.gacha_set_id == gs.id, GachaPrize.is_lose == False))).all()}  # noqa: E712
    start = (await roll_store.tally(db, gs.id, tid)).prizes
    owned = {keys.get(i) for i in [*start, *prior_prize_ids]}
    new = set()
    for r in target_rolls:
        key = keys.get(r.gacha_prize_id)
        if key is not None and key not in owned:
            new.add(r.gacha_prize_id)
            if not r.is_comp:  # コンプは同じファイルの景品も両方が新しい（回した時と同じ）
                owned.add(key)
    return new


def message_for(d: dict) -> dict:
    """再送信の本文（回した時と同じ形）。"""
    results = []
    for it in d["items"]:
        for k in range(it["count"]):
            results.append({"prize_id": it["prize_id"], "prize_name": it["prize_name"], "is_lose": it["is_lose"], "tag": it["tag"], "is_pity": k < it["pity_count"]})
    return {"results": results, "pt_spent": d["pt_spent"], "gacha_set_name": d["gacha_set_name"], "target_name": d["target_name"]}
