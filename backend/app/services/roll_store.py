"""引いた記録の置き場（2026-11-22、1 回の引きを 1 行にまとめる）。

形は 2 つあり、読む側はどちらも同じ結果になるよう、必ずこの部品を通す。
- 古い形: gacha_rolls に 1 連 1 行（今ある記録はそのまま）。
- 新しい形: gacha_draws の 1 行（seq に引いた順）＋ gacha_draw_items（景品ごと・印ごとの個数）。
  新しく引いた分はすべてこちら。

集計は lines()（2 つの形を同じ列で並べた SQL、1 行 = n 連）を使い、COUNT の代わりに SUM(n) を取る。
1 連ずつの一覧が要る所は expand()／rolls_for() で 1 連 1 個に広げる。
"""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Any, Dict, Iterable, List, Optional, Sequence

from sqlalchemy import and_, case, false, func, insert, literal, or_, select, union_all
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.gacha import GachaDraw, GachaDrawItem, GachaPrize, GachaRoll, GachaSet, GachaTargetTally

PITY, FREE, COMP, SWAP = 1, 2, 4, 8


def _flags(is_pity: bool, is_free: bool, is_comp: bool, is_swap: bool = False) -> int:
    return (PITY if is_pity else 0) | (FREE if is_free else 0) | (COMP if is_comp else 0) | (SWAP if is_swap else 0)


def _paid(is_pity, is_free, is_comp, is_swap):
    """有料の 1 回か（天井の累計に入るか、#124）。配ポス・コンプ・天井のおまけ・kind が comp/pity の引きは外し、
    確定枠で置き換えた有料の行（is_swap）は入れる。kind が NULL（入れる前の引き・引きの無い行）は普通の引き。"""
    return case((and_(is_comp == False, is_free == False, or_(is_pity == False, is_swap == True),  # noqa: E712
                      func.coalesce(GachaDraw.kind, "").notin_(("comp", "pity"))), True), else_=False)


_COLS = ("rid", "gacha_set_id", "target_id", "gacha_prize_id", "is_pity", "is_free_draw", "is_comp",
         "pt_spent", "draw_id", "rolled_at", "n", "in_cum", "paid")


def lines(name: str = "roll_lines", cols: Optional[Sequence[str]] = None, include_voided: bool = False):
    """2 つの形を同じ列で並べた SQL。列: rid（古い形は gacha_rolls.id、新しい形は -items.id）・gacha_set_id・target_id・
    gacha_prize_id・is_pity・is_free_draw・is_comp・pt_spent・draw_id・rolled_at・n（何連分か）・
    in_cum（番号の基準に入るか＝引きが無いかコンプ以外。今までの `GachaDraw.id IS NULL OR kind != 'comp'` と同じ）・
    paid（天井の累計に入る有料の 1 回か。_paid、古い形は置き換えの印が無いので置き換えた行は数えない）。
    cols で要る列だけに絞れる（n は必ず入る）。
    include_voided=True は履歴の一覧用（#274）: 取り消した引きの行も出し、列 voided（取り消しの印）を足す。
    直した古い 1 連 1 行（gacha_rolls の印つき）はどちらでも出さない（中身は新しい形の行にある）。集計には使わない。"""
    want = [c for c in _COLS if cols is None or c in cols or c == "n"]
    old = {
        "rid": GachaRoll.id, "gacha_set_id": GachaRoll.gacha_set_id, "target_id": GachaRoll.target_id,
        "gacha_prize_id": GachaRoll.gacha_prize_id, "is_pity": GachaRoll.is_pity, "is_free_draw": GachaRoll.is_free_draw,
        "is_comp": GachaRoll.is_comp, "pt_spent": GachaRoll.pt_spent, "draw_id": GachaRoll.draw_id,
        "rolled_at": GachaRoll.rolled_at, "n": literal(1),
        "in_cum": case((or_(GachaDraw.id.is_(None), GachaDraw.kind != "comp"), True), else_=False),
        "paid": _paid(GachaRoll.is_pity, GachaRoll.is_free_draw, GachaRoll.is_comp, false()),
    }
    new = {
        "rid": -GachaDrawItem.id, "gacha_set_id": GachaDrawItem.gacha_set_id, "target_id": GachaDrawItem.target_id,
        "gacha_prize_id": GachaDrawItem.gacha_prize_id, "is_pity": GachaDrawItem.is_pity, "is_free_draw": GachaDrawItem.is_free_draw,
        "is_comp": GachaDrawItem.is_comp, "pt_spent": GachaDrawItem.pt_spent, "draw_id": GachaDrawItem.draw_id,
        "rolled_at": GachaDrawItem.created_at, "n": GachaDrawItem.count,
        "in_cum": case((GachaDraw.kind != "comp", True), else_=False),
        "paid": _paid(GachaDrawItem.is_pity, GachaDrawItem.is_free_draw, GachaDrawItem.is_comp, GachaDrawItem.is_swap),
    }
    if include_voided:
        old["voided"] = new["voided"] = case((GachaDraw.voided_at.isnot(None), True), else_=False)
        want = want + ["voided"]
    # 取り消した物（A-1 の印）は数えない。印の無い記録は今までどおり
    legacy = (select(*[old[c].label(c) for c in want]).select_from(GachaRoll)
              .outerjoin(GachaDraw, GachaRoll.draw_id == GachaDraw.id)
              .where(GachaRoll.voided_at.is_(None)))
    compact = (select(*[new[c].label(c) for c in want]).select_from(GachaDrawItem)
               .join(GachaDraw, GachaDrawItem.draw_id == GachaDraw.id))
    if not include_voided:
        legacy = legacy.where(or_(GachaDraw.id.is_(None), GachaDraw.voided_at.is_(None)))
        compact = compact.where(GachaDraw.voided_at.is_(None))
    return union_all(legacy, compact).subquery(name)


def total(L):
    """何連か（COUNT の代わり）。"""
    return func.coalesce(func.sum(L.c.n), 0)


def draw_key_conds(draw_key: Optional[str], R, at) -> list:
    """1 回の引きの key（d<引き> か、引きの無い古い 1 連 1 行の束の r<最初の行>）の条件。R は GachaRoll・GachaDrawItem・lines の列。"""
    if not draw_key:
        return []
    try:
        kind, n = draw_key[0], int(draw_key[1:])
    except (ValueError, IndexError):
        return [false()]
    if kind == "d":
        return [R.draw_id == n]
    if kind == "r":
        one = lambda col: select(col).where(GachaRoll.id == n).scalar_subquery()  # noqa: E731
        return [R.draw_id.is_(None), R.gacha_set_id == one(GachaRoll.gacha_set_id), R.target_id == one(GachaRoll.target_id),
                at == one(GachaRoll.rolled_at)]
    return [false()]


async def count_rolls(db: AsyncSession, *conds, cum_only: bool = False, no_pity: bool = False, paid_only: bool = False) -> int:
    L = lines()
    where = [c(L) if callable(c) else c for c in conds]
    if cum_only:
        where.append(L.c.in_cum == True)  # noqa: E712
    if no_pity:
        where.append(L.c.is_pity == False)  # noqa: E712
    if paid_only:
        where.append(L.c.paid == True)  # noqa: E712
    return int(await db.scalar(select(total(L)).where(*where)) or 0)


async def count_paid(db: AsyncSession, gacha_set_id: int, target_id: Optional[int]) -> int:
    """天井の累計（記録＋取り込みの開始値）。既定は有料の 1 回だけ。ガチャが「無料の回も含める」なら配ポスの無料分も数える。"""
    base = (lambda L: L.c.gacha_set_id == gacha_set_id, lambda L: L.c.target_id == target_id)
    gacha_set = await db.get(GachaSet, gacha_set_id)
    if gacha_set is not None and gacha_set.pity_counts_free:
        # 記録の無料行はコンプ（is_comp か、引きの kind が comp）だけ外して数える。確定枠で置き換えた無料分行も数える（有料の is_swap と同じ）
        L = lines()
        free = and_(L.c.is_free_draw == True, L.c.is_comp == False, L.c.in_cum == True)  # noqa: E712
        recorded = int(await db.scalar(select(total(L)).where(*[c(L) for c in base], or_(L.c.paid == True, free))) or 0)  # noqa: E712
    else:
        recorded = await count_rolls(db, *base, paid_only=True)
    # 取り込みの開始値（#228）は有料の累計だけを持つ。記録から消えた無料分は数えない
    # shortcut: 消えた無料分まで数える必要が出たら GachaTargetTally に列を足す
    return recorded + (await tally(db, gacha_set_id, target_id)).paid_rolls


@dataclass
class Tally:
    """取り込みの開始値（#228）。"""
    paid_rolls: int = 0
    pt_spent: int = 0
    haipos_used: bool = False
    prizes: Dict[int, int] = field(default_factory=dict)


async def tally(db: AsyncSession, gacha_set_id: int, target_id: Optional[int], *, everyone: bool = False) -> Tally:
    """開始値（gacha_target_tallies、取り込みで 1 行）。そのリスナーの分。everyone=True はそのガチャの全員の和。
    target_id=None（まだいない人の試し引き）は lines() の数えと同じく 0。"""
    q = select(GachaTargetTally).where(GachaTargetTally.gacha_set_id == gacha_set_id)
    if not everyone:
        q = q.where(GachaTargetTally.target_id == target_id)
    out = Tally()
    for t in (await db.scalars(q)).all():
        out.paid_rolls += t.paid_rolls
        out.pt_spent += t.pt_spent
        out.haipos_used = out.haipos_used or t.haipos_used
        for pid, n in (t.prizes or {}).items():
            out.prizes[int(pid)] = out.prizes.get(int(pid), 0) + int(n)
    return out


@dataclass
class TargetRollSnapshot:
    """1 回のロールに必要なターゲットの集計スナップショット（tally 1 回 + lines() 集計 1 回）。"""
    current_count: int = 0
    paid_before: int = 0
    already_owned_prize_ids: set[int] = field(default_factory=set)
    already_owned_file_ids: set[int] = field(default_factory=set)
    drawn_prize_ids: set[int] = field(default_factory=set)
    current_points: int = 0
    cum_pt_before: int = 0
    haipos_used: bool = False


async def target_roll_snapshot(
    db: AsyncSession,
    gacha_set_id: int,
    target_id: Optional[int],
    *,
    pity_counts_free: bool = False,
    prizes: Optional[Sequence[GachaPrize]] = None,
) -> TargetRollSnapshot:
    """ロール 1 回に必要なターゲット履歴を tally 1 回 + lines() グループ集計 1 回でまとめて取得する。"""
    if target_id is None:
        return TargetRollSnapshot()

    t = await tally(db, gacha_set_id, target_id)

    L = lines(cols=(
        "gacha_set_id", "target_id", "gacha_prize_id",
        "is_pity", "is_free_draw", "is_comp", "pt_spent", "in_cum", "paid",
    ))
    if pity_counts_free:
        paid_cond = or_(
            L.c.paid == True,  # noqa: E712
            and_(L.c.is_free_draw == True, L.c.is_comp == False, L.c.in_cum == True),  # noqa: E712
        )
    else:
        paid_cond = L.c.paid == True  # noqa: E712

    rows = (await db.execute(
        select(
            L.c.gacha_prize_id,
            GachaPrize.id,
            GachaPrize.file_id,
            GachaPrize.is_lose,
            func.coalesce(func.sum(case((L.c.in_cum == True, L.c.n), else_=0)), 0),  # noqa: E712
            func.coalesce(func.sum(case((paid_cond, L.c.n), else_=0)), 0),
            func.coalesce(
                func.sum(
                    case(
                        (and_(L.c.is_pity == False, L.c.is_free_draw == False, GachaPrize.id.isnot(None)),  # noqa: E712
                         func.coalesce(GachaPrize.point_value, 0) * L.c.n),
                        else_=0,
                    )
                ),
                0,
            ),
            func.coalesce(func.sum(case((L.c.is_comp == False, L.c.pt_spent), else_=0)), 0),  # noqa: E712
        )
        .select_from(L)
        .outerjoin(GachaPrize, L.c.gacha_prize_id == GachaPrize.id)
        .where(L.c.gacha_set_id == gacha_set_id, L.c.target_id == target_id)
        .group_by(L.c.gacha_prize_id, GachaPrize.id, GachaPrize.file_id, GachaPrize.is_lose)
    )).all()

    current_count = 0
    recorded_paid = 0
    current_points = 0
    recorded_pt = 0
    owned_prize_ids: set[int] = set()
    owned_file_ids: set[int] = set()
    drawn_prize_ids: set[int] = set()

    for raw_pid, prize_id, file_id, is_lose, cum_n, paid_n, points_sum, pt_sum in rows:
        current_count += int(cum_n or 0)
        recorded_paid += int(paid_n or 0)
        current_points += int(points_sum or 0)
        recorded_pt += int(pt_sum or 0)
        if raw_pid is not None:
            drawn_prize_ids.add(int(raw_pid))
        if prize_id is not None and not is_lose:
            owned_prize_ids.add(int(prize_id))
            if file_id is not None:
                owned_file_ids.add(int(file_id))

    start_prize_ids = set(t.prizes)
    if start_prize_ids:
        drawn_prize_ids.update(start_prize_ids)
        if prizes is not None:
            for p in prizes:
                if p.id in start_prize_ids and p.gacha_set_id == gacha_set_id and not p.is_lose:
                    owned_prize_ids.add(p.id)
                    if p.file_id is not None:
                        owned_file_ids.add(p.file_id)
        else:
            tally_rows = (await db.execute(
                select(GachaPrize.id, GachaPrize.file_id).where(
                    GachaPrize.id.in_(start_prize_ids),
                    GachaPrize.gacha_set_id == gacha_set_id,
                    GachaPrize.is_lose == False,  # noqa: E712
                )
            )).all()
            for pid, fid in tally_rows:
                owned_prize_ids.add(int(pid))
                if fid is not None:
                    owned_file_ids.add(int(fid))

    return TargetRollSnapshot(
        current_count=current_count,
        paid_before=recorded_paid + t.paid_rolls,
        already_owned_prize_ids=owned_prize_ids,
        already_owned_file_ids=owned_file_ids,
        drawn_prize_ids=drawn_prize_ids,
        current_points=current_points,
        cum_pt_before=recorded_pt + t.pt_spent,
        haipos_used=t.haipos_used,
    )


async def sum_pt(db: AsyncSession, *conds) -> int:
    L = lines()
    where = [c(L) if callable(c) else c for c in conds]
    return int(await db.scalar(select(func.coalesce(func.sum(L.c.pt_spent), 0)).where(*where)) or 0)


async def pity_pt(db: AsyncSession, gacha_set_id: int, target_id: Optional[int]) -> int:
    """累計 pt の天井（total_pt）と回す画面の pt（記録＋取り込みの開始値）。コンプの引きの pt は数えない
    （端末の tally.ts・draw.ts と同じ、#560）。コンプの pt は使った pt として記録には残る。"""
    # コンプの行は必ず is_comp の印を持つ（in_cum は kind が NULL の古い引きも外すので使わない）
    recorded = await sum_pt(db, lambda L: L.c.gacha_set_id == gacha_set_id, lambda L: L.c.target_id == target_id,
                            lambda L: L.c.is_comp == False)  # noqa: E712
    return recorded + (await tally(db, gacha_set_id, target_id)).pt_spent


async def draw_totals(db: AsyncSession, *conds) -> tuple[int, int]:
    """（引いた回数, 連数）。1 回の引きの数え方は履歴の 1 回 1 行（#274）と同じ: 引きの行がある物は引きごと、
    引きの無い古い 1 連 1 行は同じガチャ・メンバー・時刻の束を 1 回とする。"""
    L = lines(cols=("draw_id", "gacha_set_id", "target_id", "rolled_at"))
    where = [c(L) if callable(c) else c for c in conds]
    lat = case((L.c.draw_id.is_(None), L.c.rolled_at), else_=None)
    grp = (select(total(L).label("n")).where(*where)
           .group_by(L.c.draw_id, L.c.gacha_set_id, L.c.target_id, lat).subquery())
    draws, rolls = (await db.execute(select(func.count(), func.coalesce(func.sum(grp.c.n), 0)).select_from(grp))).one()
    return int(draws), int(rolls)


async def max_roll_number(db: AsyncSession, gacha_set_id: int, target_id: int) -> int:
    old = await db.scalar(select(func.coalesce(func.max(GachaRoll.roll_number), 0)).where(
        GachaRoll.gacha_set_id == gacha_set_id, GachaRoll.target_id == target_id)) or 0
    new = await db.scalar(select(func.coalesce(func.max(GachaDraw.first_roll + GachaDraw.roll_count - 1), 0)).where(
        GachaDraw.gacha_set_id == gacha_set_id, GachaDraw.target_id == target_id, GachaDraw.seq.isnot(None))) or 0
    return int(max(old, new))


async def set_roll_counts(db: AsyncSession, gacha_set_ids: Sequence[int]) -> Dict[int, int]:
    """ガチャごとの連数（gacha_set.rolls の数の代わり。全部の行を読まない）。"""
    if not gacha_set_ids:
        return {}
    L = lines()
    rows = await db.execute(select(L.c.gacha_set_id, total(L)).where(L.c.gacha_set_id.in_(list(gacha_set_ids))).group_by(L.c.gacha_set_id))
    return {int(s): int(n) for s, n in rows.all()}


def set_stats():
    """ガチャごとの連数と最後に引いた時刻の SQL（一覧の表示・最近回した順）。列: gacha_set_id・roll_count・last_rolled_at。"""
    L = lines(cols=("gacha_set_id", "rolled_at"))
    return (
        select(L.c.gacha_set_id, total(L).label("roll_count"), func.max(L.c.rolled_at).label("last_rolled_at"))
        .group_by(L.c.gacha_set_id)
        .subquery()
    )


async def tallied_sets(db: AsyncSession, gacha_set_ids: Sequence[int]) -> set:
    """取り込みの開始値（#228）を持つガチャ。記録が全部消えていても抽選済みとして扱う（表示の連数には足さない）。"""
    if not gacha_set_ids:
        return set()
    return set((await db.scalars(
        select(GachaTargetTally.gacha_set_id).where(GachaTargetTally.gacha_set_id.in_(list(gacha_set_ids))).distinct()
    )).all())


async def sets_with_rolls(db: AsyncSession, gacha_set_ids: Sequence[int]) -> set:
    """一度でも引いたガチャ（確率に効く欄を止める判定）。取り消した引きの行も数える（4b: 記録が景品を指したまま残るため）。
    取り込みの開始値だけのガチャも（#228）。個数直しで中身が 0 個になった引きの行も（メンバーを指したまま残るため、#582）。
    表示の連数（set_roll_counts）とは別。"""
    if not gacha_set_ids:
        return set()
    drawn = or_(select(GachaRoll.id).where(GachaRoll.gacha_set_id == GachaSet.id).exists(),
                select(GachaDrawItem.id).where(GachaDrawItem.gacha_set_id == GachaSet.id).exists(),
                select(GachaDraw.id).where(GachaDraw.gacha_set_id == GachaSet.id).exists())
    out = set((await db.scalars(select(GachaSet.id).where(GachaSet.id.in_(list(gacha_set_ids)), drawn))).all())
    return out | await tallied_sets(db, gacha_set_ids)


async def set_has_rolls(db: AsyncSession, gacha_set_id: int) -> bool:
    return gacha_set_id in await sets_with_rolls(db, [gacha_set_id])


# ---- 書く ----

def build_seq(rolls: Sequence[dict]) -> tuple[dict, Optional[int]]:
    """1 連ずつの dict（gacha_prize_id・roll_number・is_pity・is_free_draw・is_comp・is_swap（無ければ false）・pt_spent）から seq を作る。"""
    pal: List[int] = []
    pos: Dict[int, int] = {}
    idx: List[int] = []
    flags: Dict[str, int] = {}
    pts: Dict[str, int] = {}
    first = rolls[0]["roll_number"] if rolls else None
    contiguous = True
    for k, r in enumerate(rolls):
        pid = int(r["gacha_prize_id"])
        j = pos.get(pid)
        if j is None:
            j = pos[pid] = len(pal)
            pal.append(pid)
        idx.append(j)
        f = _flags(r.get("is_pity"), r.get("is_free_draw"), r.get("is_comp"), r.get("is_swap"))
        if f:
            flags[str(k)] = f
        pt = int(r.get("pt_spent") or 0)
        if pt:
            pts[str(k)] = pt
        if r["roll_number"] != first + k:
            contiguous = False
    seq: Dict[str, Any] = {"v": 1, "p": pal, "i": idx}
    if flags:
        seq["f"] = flags
    if pts:
        seq["pt"] = pts
    if not contiguous:
        seq["r"] = [int(r["roll_number"]) for r in rolls]  # 番号が飛ぶとき（今の書き方では出ない）
    return seq, first


async def write_draw(
    db: AsyncSession,
    *,
    gacha_set_id: int,
    target_id: int,
    rolls: Sequence[dict],
    draw: Optional[GachaDraw] = None,
    kind: Optional[str] = None,
    local_id: Optional[str] = None,
    created_at: Optional[datetime] = None,
) -> Optional[GachaDraw]:
    """1 回の引きを新しい形で書く。rolls が空なら何も書かない（draw を渡されていたら、そのまま返す）。"""
    if not rolls:
        return draw
    now = created_at or datetime.now(timezone.utc)
    seq, first = build_seq(rolls)
    roll_count = len(rolls)
    pt_total = sum(int(r.get("pt_spent") or 0) for r in rolls)
    if draw is None:
        draw = GachaDraw(
            gacha_set_id=gacha_set_id,
            target_id=target_id,
            kind=kind,
            local_id=local_id,
            created_at=now,
            seq=seq,
            first_roll=first,
            roll_count=roll_count,
            pt_total=pt_total,
        )
        db.add(draw)
        await db.flush()
    else:
        if draw.created_at is None:
            draw.created_at = now
        draw.seq = seq
        draw.first_roll = first
        draw.roll_count = roll_count
        draw.pt_total = pt_total
        await db.flush()
    at = draw.created_at or now
    groups: Dict[tuple, List[int]] = {}
    for r in rolls:
        key = (int(r["gacha_prize_id"]), bool(r.get("is_pity")), bool(r.get("is_free_draw")), bool(r.get("is_comp")), bool(r.get("is_swap")))
        g = groups.get(key)
        if g is None:
            groups[key] = [1, int(r.get("pt_spent") or 0)]
        else:
            g[0] += 1
            g[1] += int(r.get("pt_spent") or 0)
    await db.execute(insert(GachaDrawItem), [
        dict(draw_id=draw.id, gacha_set_id=gacha_set_id, target_id=target_id, gacha_prize_id=pid,
             is_pity=p, is_free_draw=fr, is_comp=c, is_swap=sw, count=n, pt_spent=pt, created_at=at)
        for (pid, p, fr, c, sw), (n, pt) in groups.items()
    ])
    return draw


# ---- 1 連ずつに広げる ----

@dataclass
class RollView:
    """1 連の記録（古い形の GachaRoll と同じ名前の属性）。新しい形では id は "d<引きの id>-<順番>"。"""
    id: Any
    gacha_set_id: int
    target_id: int
    gacha_prize_id: int
    roll_number: int
    is_pity: bool
    is_free_draw: bool
    is_comp: bool
    pt_spent: int
    draw_id: Optional[int]
    rolled_at: Optional[datetime]
    draw_index: Optional[int] = None
    voided: bool = False
    is_swap: bool = False
    prize: Any = None
    target: Any = None
    gacha_set: Any = None
    extra: Dict[str, Any] = field(default_factory=dict)


def expand(draw: GachaDraw) -> List[RollView]:
    seq = draw.seq or {}
    pal, idx = seq.get("p") or [], seq.get("i") or []
    flags, pts, nums = seq.get("f") or {}, seq.get("pt") or {}, seq.get("r")
    first = draw.first_roll or 1
    out = []
    for k, j in enumerate(idx):
        f = int(flags.get(str(k), 0))
        out.append(RollView(
            id=f"d{draw.id}-{k}", gacha_set_id=draw.gacha_set_id, target_id=draw.target_id, gacha_prize_id=int(pal[j]),
            roll_number=int(nums[k]) if nums else first + k, is_pity=bool(f & PITY), is_free_draw=bool(f & FREE),
            is_comp=bool(f & COMP), pt_spent=int(pts.get(str(k), 0)), draw_id=draw.id, rolled_at=draw.created_at, draw_index=k,
            voided=draw.voided_at is not None, is_swap=bool(f & SWAP),
        ))
    return out


def from_legacy(r: GachaRoll) -> RollView:
    return RollView(
        id=r.id, gacha_set_id=r.gacha_set_id, target_id=r.target_id, gacha_prize_id=r.gacha_prize_id,
        roll_number=r.roll_number, is_pity=bool(r.is_pity), is_free_draw=bool(r.is_free_draw), is_comp=bool(r.is_comp),
        pt_spent=int(r.pt_spent or 0), draw_id=r.draw_id, rolled_at=r.rolled_at, voided=r.voided_at is not None,
    )


async def rolls_for(db: AsyncSession, *, gacha_set_ids: Optional[Iterable[int]] = None, target_id: Optional[int] = None,
                    order: str = "roll", include_voided: bool = False) -> List[RollView]:
    """条件に合う全部の 1 連（古い形＋新しい形）。order="roll" はガチャ・人・番号順、"new" は新しい順。"""
    lq = select(GachaRoll)
    dq = select(GachaDraw).where(GachaDraw.seq.isnot(None))
    if not include_voided:
        lq = lq.where(GachaRoll.voided_at.is_(None))
        dq = dq.where(GachaDraw.voided_at.is_(None))
    if gacha_set_ids is not None:
        ids = list(gacha_set_ids)
        if not ids:
            return []
        lq = lq.where(GachaRoll.gacha_set_id.in_(ids))
        dq = dq.where(GachaDraw.gacha_set_id.in_(ids))
    if target_id is not None:
        lq = lq.where(GachaRoll.target_id == target_id)
        dq = dq.where(GachaDraw.target_id == target_id)
    out = [from_legacy(r) for r in (await db.scalars(lq.order_by(GachaRoll.id))).all()]
    for d in (await db.scalars(dq.order_by(GachaDraw.id))).all():
        out.extend(expand(d))
    if order == "id":
        return out  # 書いた順（古い形の id 順、その後に新しい形の引きの順）
    if order == "new":
        far = datetime.min.replace(tzinfo=timezone.utc)
        out.sort(key=lambda r: (_aware(r.rolled_at) or far, _sort_id(r)), reverse=True)
    else:
        out.sort(key=lambda r: (r.gacha_set_id, r.target_id, r.roll_number, _sort_id(r)))
    return out


def _aware(dt: Optional[datetime]) -> Optional[datetime]:
    if dt is None:
        return None
    return dt if dt.tzinfo else dt.replace(tzinfo=timezone.utc)


def _sort_id(r: RollView):
    # 同じ時刻の中: 古い形は id、新しい形は（引きの id, 順番）。新しい形を後ろに置く
    return (1, r.draw_id or 0, r.draw_index or 0) if r.draw_index is not None else (0, r.id, 0)


async def hydrate(db: AsyncSession, rolls: List[RollView], *, prize: bool = True, target: bool = False, gacha_set: bool = False) -> List[RollView]:
    """景品・人・ガチャをまとめて読んで付ける（1 連ごとに読まない）。"""
    from sqlalchemy.orm import selectinload
    from app.models.gacha import GachaPrize, GachaSet
    from app.models.target import Target
    if prize:
        ids = {r.gacha_prize_id for r in rolls}
        m = {p.id: p for p in (await db.scalars(select(GachaPrize).options(selectinload(GachaPrize.tag), selectinload(GachaPrize.file)).where(GachaPrize.id.in_(ids)))).all()} if ids else {}
        for r in rolls:
            r.prize = m.get(r.gacha_prize_id)
    if target:
        ids = {r.target_id for r in rolls}
        m = {t.id: t for t in (await db.scalars(select(Target).where(Target.id.in_(ids)))).all()} if ids else {}
        for r in rolls:
            r.target = m.get(r.target_id)
    if gacha_set:
        ids = {r.gacha_set_id for r in rolls}
        m = {s.id: s for s in (await db.scalars(select(GachaSet).where(GachaSet.id.in_(ids)))).all()} if ids else {}
        for r in rolls:
            r.gacha_set = m.get(r.gacha_set_id)
    return rolls


async def page_new_first(db: AsyncSession, legacy_q, items_q, offset: int, limit: int) -> List[RollView]:
    """新しい順の 1 ページ。legacy_q は条件つきの select(GachaRoll.id, GachaRoll.rolled_at)、
    items_q は条件つきの select(GachaDrawItem.draw_id, GachaDrawItem.gacha_prize_id, is_pity, is_free_draw, is_comp, count, created_at)。
    どちらも絞り込みは済ませておく（景品・人・ガチャ・日時）。新しい形は条件に合う（景品・印）だけを広げる。"""
    need = offset + limit
    far = datetime.min.replace(tzinfo=timezone.utc)
    old = (await db.execute(legacy_q.order_by(GachaRoll.rolled_at.desc(), GachaRoll.id.desc()).limit(need))).all()
    items = (await db.execute(items_q)).all()
    by_draw: Dict[int, dict] = {}
    for draw_id, pid, p, fr, c, n, at in items:
        b = by_draw.setdefault(draw_id, {"at": at, "n": 0, "keys": set()})
        b["n"] += int(n)
        b["keys"].add((int(pid), bool(p), bool(fr), bool(c)))
    blocks = sorted(by_draw.items(), key=lambda kv: (_aware(kv[1]["at"]) or far, kv[0]), reverse=True)
    # 時刻で 2 本を合わせる（新しい形の引きは 1 塊、中は順番の新しい方から）
    seq_out: List[tuple] = []
    oi = bi = 0
    got = 0
    while got < need and (oi < len(old) or bi < len(blocks)):
        o_at = _aware(old[oi][1]) if oi < len(old) else None
        b_at = _aware(blocks[bi][1]["at"]) if bi < len(blocks) else None
        take_block = b_at is not None and (o_at is None or b_at >= o_at)
        if take_block:
            seq_out.append(("d", blocks[bi][0], blocks[bi][1]))
            got += blocks[bi][1]["n"]
            bi += 1
        else:
            seq_out.append(("o", old[oi][0], None))
            got += 1
            oi += 1
    draw_ids = [x[1] for x in seq_out if x[0] == "d"]
    draws = {d.id: d for d in (await db.scalars(select(GachaDraw).where(GachaDraw.id.in_(draw_ids)))).all()} if draw_ids else {}
    old_ids = [x[1] for x in seq_out if x[0] == "o"]
    olds = {r.id: r for r in (await db.scalars(select(GachaRoll).where(GachaRoll.id.in_(old_ids)))).all()} if old_ids else {}
    flat: List[RollView] = []
    for kind, key, b in seq_out:
        if kind == "o":
            flat.append(from_legacy(olds[key]))
        else:
            rs = [r for r in expand(draws[key]) if (r.gacha_prize_id, r.is_pity, r.is_free_draw, r.is_comp) in b["keys"]]
            flat.extend(reversed(rs))
    return flat[offset:offset + limit]
