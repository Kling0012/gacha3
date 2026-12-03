"""公開イベントのページ（D8・D11、2026-11-21 設計案）。ログイン不要。

配信者が「公開ページ」（is_public）にしたイベントだけ。今の本番の /projects/:id と同じく、
ガチャと説明・引いた記録を出す。下書きのガチャは出さない。
"""
import math
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.database import get_db
from app.models.gacha import GachaDrawItem, GachaPrize, GachaRoll, GachaSet, GachaSetStatus
from app.services import roll_store
from app.models.project import Project
from app.models.user import User

router = APIRouter()
SHOWN = (GachaSetStatus.ACTIVE.value, GachaSetStatus.DISTRIBUTED.value)


async def _public(db: AsyncSession, project_id: int) -> Project:
    p = await db.get(Project, project_id)
    if p is None or not p.is_public or p.is_solo:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="公開されたイベントが見つかりません")
    return p


@router.get("/projects/{project_id}")
async def public_project(project_id: int, db: AsyncSession = Depends(get_db)):
    p = await _public(db, project_id)
    owner = await db.get(User, p.created_by)
    set_ids = (await db.scalars(select(GachaSet.id).where(GachaSet.project_id == project_id))).all()
    counts = await roll_store.set_roll_counts(db, list(set_ids))
    sets = (await db.execute(select(GachaSet).where(GachaSet.project_id == project_id, GachaSet.status.in_(SHOWN))
                             .order_by(GachaSet.sort_order, GachaSet.id))).scalars().all()
    return {
        "id": p.id, "name": p.name, "description": p.description,
        "streamer_name": owner.username if owner else None,
        "sets": [{"id": s.id, "name": s.name, "description": s.description, "status": s.status,
                  "draw_mode": s.draw_mode, "roll_count": int(counts.get(s.id, 0))} for s in sets],
    }


@router.get("/projects/{project_id}/history")
async def public_history(
    project_id: int,
    gacha_set_id: Optional[int] = Query(None),
    page: int = Query(1, ge=1),
    page_size: int = Query(50, ge=1, le=200),
    db: AsyncSession = Depends(get_db),
):
    await _public(db, project_id)
    def _conds(R):
        conds = [GachaSet.project_id == project_id, GachaSet.status.in_(SHOWN)]
        if gacha_set_id:
            conds.append(R.gacha_set_id == gacha_set_id)
        return conds
    I = GachaDrawItem
    total = await roll_store.count_rolls(db, lambda L: L.c.gacha_set_id.in_(
        select(GachaSet.id).where(GachaSet.project_id == project_id, GachaSet.status.in_(SHOWN), *( [GachaSet.id == gacha_set_id] if gacha_set_id else []))))
    from app.models.gacha import GachaDraw
    legacy_q = (select(GachaRoll.id, GachaRoll.rolled_at).join(GachaSet, GachaRoll.gacha_set_id == GachaSet.id)
                .outerjoin(GachaDraw, GachaDraw.id == GachaRoll.draw_id)
                .where(*_conds(GachaRoll), GachaRoll.voided_at.is_(None), GachaDraw.voided_at.is_(None)))
    items_q = (select(I.draw_id, I.gacha_prize_id, I.is_pity, I.is_free_draw, I.is_comp, I.count, I.created_at)
               .join(GachaSet, I.gacha_set_id == GachaSet.id).join(GachaDraw, GachaDraw.id == I.draw_id)
               .where(*_conds(I), GachaDraw.voided_at.is_(None)))
    rows = await roll_store.page_new_first(db, legacy_q, items_q, (page - 1) * page_size, page_size)
    await roll_store.hydrate(db, rows, target=True, gacha_set=True)
    items = []
    for r in rows:
        set_name = r.gacha_set.name if r.gacha_set else None
        t, pz = r.target, r.prize
        tag = pz.tag if pz else None
        items.append({
            "id": r.id,
            # アーカイブした人は書き換え前の名前（#131 と同じ）
            "target_name": (t.archived_name if t.is_archived and t.archived_name else t.name) if t else None,
            "gacha_set_name": set_name,
            "prize_name": pz.name if pz else None,
            "is_lose": bool(pz.is_lose) if pz else False,
            "is_pity": bool(r.is_pity),
            "tag": {"name": tag.name, "color": tag.color} if tag else None,
            "rolled_at": r.rolled_at.isoformat() if r.rolled_at else None,
        })
    return {"items": items, "total": total, "page": page, "page_size": page_size,
            "pages": math.ceil(total / page_size) if total else 0}
