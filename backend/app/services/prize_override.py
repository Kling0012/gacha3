"""メンバーごとのファイル（#383）。

ある人が景品 P で受け取るファイル＝その人の割当があれば割当のファイル、無ければ P のファイル。
受け取りページ・1 件のダウンロードの認可・ZIP・配信者の履歴・自分の景品・受け取り一覧は、この解決だけを使う。
在庫は今まで通り景品のファイルで数える（割当は同じ景品の人ごとの差し替え）。
"""
from typing import Dict, Iterable, List, Tuple

from sqlalchemy import and_, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.file import File
from app.models.gacha import GachaPrize, PrizeFileOverride
from app.models.target import Target


def join(sel, L):
    """引いた行（roll_store.lines の L）に景品と、その人の割当を付ける。file_id() と組で使う。"""
    return (sel.join(GachaPrize, L.c.gacha_prize_id == GachaPrize.id)
            .outerjoin(PrizeFileOverride, and_(PrizeFileOverride.gacha_prize_id == L.c.gacha_prize_id,
                                               PrizeFileOverride.target_id == L.c.target_id)))


def file_id():
    """その人が受け取るファイルの id（SQL の式）。"""
    return func.coalesce(PrizeFileOverride.file_id, GachaPrize.file_id)


async def files_of(db: AsyncSession, target_id: int) -> Dict[int, File]:
    """1 人分の割当: {景品の id: 割当のファイル}。"""
    rows = (await db.execute(
        select(PrizeFileOverride.gacha_prize_id, File)
        .join(File, File.id == PrizeFileOverride.file_id)
        .where(PrizeFileOverride.target_id == target_id)
    )).all()
    return {pid: f for pid, f in rows}


async def file_ids_of(db: AsyncSession, pairs: Iterable[Tuple[int, int]]) -> Dict[Tuple[int, int], int]:
    """まとめて引く版: {(メンバーの id, 景品の id): 割当のファイルの id}。割当の無い組は入らない。"""
    want = set(pairs)
    if not want:
        return {}
    rows = (await db.execute(
        select(PrizeFileOverride.target_id, PrizeFileOverride.gacha_prize_id, PrizeFileOverride.file_id)
        .where(PrizeFileOverride.target_id.in_({t for t, _ in want}),
               PrizeFileOverride.gacha_prize_id.in_({p for _, p in want}))
    )).all()
    return {(t, p): f for t, p, f in rows if (t, p) in want}


def _out(o: PrizeFileOverride, t: Target, f: File) -> dict:
    return {
        "id": o.id, "target_id": t.id,
        "target_name": t.archived_name if t.is_archived and t.archived_name else t.name,
        "file_id": f.id, "file_name": f.original_name, "file_type": f.file_type,
    }


async def list_for_prize(db: AsyncSession, prize_id: int) -> List[dict]:
    rows = (await db.execute(
        select(PrizeFileOverride, Target, File)
        .join(Target, Target.id == PrizeFileOverride.target_id)
        .join(File, File.id == PrizeFileOverride.file_id)
        .where(PrizeFileOverride.gacha_prize_id == prize_id)
        .order_by(PrizeFileOverride.id)
    )).all()
    return [_out(o, t, f) for o, t, f in rows]


async def set_file(db: AsyncSession, prize_id: int, target: Target, f: File) -> dict:
    """割当を設定する。同じ人に既にあればファイルを置き換える。"""
    o = await db.scalar(select(PrizeFileOverride).where(
        PrizeFileOverride.gacha_prize_id == prize_id, PrizeFileOverride.target_id == target.id))
    if o is None:
        o = PrizeFileOverride(gacha_prize_id=prize_id, target_id=target.id, file_id=f.id)
        db.add(o)
    else:
        o.file_id = f.id
    await db.commit()
    await db.refresh(o)
    return _out(o, target, f)
