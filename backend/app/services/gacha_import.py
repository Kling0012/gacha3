"""イベントのガチャの並びと、既存のガチャをイベントへ取り込む（#356）。

単体のガチャ（#346 案 A）: projects.is_solo=true の隠れたイベント 1 行に、ガチャちょうど 1 個。
- move: 単体のガチャをイベントへ移す。ガチャ・メンバーの id は変えないので、引いた記録・天井の数え・pt・
  受け取りリンクはそのまま付いてくる。隠れたイベントに付いている行（等級・メンバー・受け取り・直した記録）だけ付け替える。
- copy: ほかのイベントのガチャを写す（copy_gacha_set_across と同じ。元は残る）。
取り込みは 1 つの取引: 検証で読んだ行をそのまま実行に使い（id で読み直さない）、途中で commit しない。失敗は全部戻す。
"""
from typing import Dict, List, Sequence, Tuple

from fastapi import HTTPException, status
from sqlalchemy import case, func, select, update
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.models.distribution import Distribution
from app.models.gacha import GachaDrawLog, GachaPrize, GachaSet, GachaSetStatus
from app.models.prize_tag import PrizeTag
from app.models.project import Project
from app.models.target import Target
from app.services import roll_store
from app.services.gacha_engine import copy_loaded_set_across
from app.services.prize_tag import rules_for_set, tag_for_set


async def owned_event(db: AsyncSession, user_id: int, project_id: int) -> Project:
    """自分の、単体の置き場でないイベント。違えば 404（他人のイベントがあるかどうかも見せない）。"""
    p = await db.get(Project, project_id)
    if p is None or p.created_by != user_id or p.is_solo:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="イベントが見つかりません")
    return p


async def reorder(db: AsyncSession, project_id: int, ids: Sequence[int]) -> List[int]:
    """そのイベントの全部のガチャ（終えた物も）をちょうど 1 回ずつ並べた時だけ、その順にする。"""
    have = set((await db.scalars(select(GachaSet.id).where(GachaSet.project_id == project_id))).all())
    if len(ids) != len(set(ids)) or set(ids) != have:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                            detail="このイベントのガチャをすべて 1 回ずつ並べてください")
    if ids:
        # 検証した id だけを書く。検証の後に入ったガチャは before_insert が付けた最後の位置のまま
        await db.execute(update(GachaSet).where(GachaSet.project_id == project_id, GachaSet.id.in_(ids))
                         .values(sort_order=case({sid: i for i, sid in enumerate(ids)}, value=GachaSet.id)))
    await db.commit()
    return list(ids)


async def _event_tag_names(db: AsyncSession, project_id: int) -> set:
    return set((await db.scalars(select(PrizeTag.name).where(PrizeTag.project_id == project_id))).all())


async def _set_tag_names(db: AsyncSession, set_ids: Sequence[int]) -> Dict[int, List[str]]:
    """ガチャごとの等級の名前（そのガチャの等級と、景品が指す等級）。等級の並び順。"""
    if not set_ids:
        return {}
    own = select(PrizeTag.gacha_set_id, PrizeTag.name, PrizeTag.sort_order, PrizeTag.id).where(PrizeTag.gacha_set_id.in_(set_ids))
    used = (select(GachaPrize.gacha_set_id, PrizeTag.name, PrizeTag.sort_order, PrizeTag.id)
            .join(PrizeTag, PrizeTag.id == GachaPrize.tag_id).where(GachaPrize.gacha_set_id.in_(set_ids)))
    out: Dict[int, List[str]] = {}
    for sid, name, order, tid in sorted((await db.execute(own.union(used))).all(), key=lambda r: (r[2] or 0, r[3])):
        names = out.setdefault(sid, [])
        if name not in names:
            names.append(name)
    return out


async def import_sources(db: AsyncSession, user_id: int, dest: Project) -> List[dict]:
    """取り込める物: 自分のほかのイベントのガチャ（copy）と単体のガチャ（move）。最近回した順。"""
    stats = roll_store.set_stats()
    rows = (await db.execute(
        select(GachaSet.id, GachaSet.name, GachaSet.status, Project.id, Project.name, Project.is_solo,
               stats.c.last_rolled_at, func.coalesce(stats.c.roll_count, 0))
        .join(Project, Project.id == GachaSet.project_id)
        .outerjoin(stats, stats.c.gacha_set_id == GachaSet.id)
        .where(Project.created_by == user_id, GachaSet.project_id != dest.id)
        .order_by(stats.c.last_rolled_at.desc().nulls_last(), GachaSet.id.desc())
    )).all()
    names = await _set_tag_names(db, [r[0] for r in rows])
    have = await _event_tag_names(db, dest.id)
    return [{
        "gacha_set_id": sid, "name": name, "status": st, "mode": "move" if solo else "copy",
        "project_id": pid, "project_name": None if solo else pname,
        "last_rolled_at": last, "roll_count": int(n or 0),
        "tag_names": names.get(sid, []), "new_tag_names": [x for x in names.get(sid, []) if x not in have],
    } for sid, name, st, pid, pname, solo, last, n in rows]


async def copy_sources(db: AsyncSession, user_id: int, dest: Project) -> List[dict]:
    """コピー元のガチャ一覧（自分の非単体イベントすべて）。このイベントを先に、ほかはイベント作成日の新しい順・手動並び順。"""
    prize_counts = (
        select(
            GachaPrize.gacha_set_id.label("gacha_set_id"),
            func.count(GachaPrize.id).label("prize_count"),
        )
        .group_by(GachaPrize.gacha_set_id)
        .subquery()
    )
    rows = (await db.execute(
        select(
            GachaSet.id,
            GachaSet.name,
            GachaSet.project_id,
            Project.name.label("project_name"),
            GachaSet.draw_mode,
            func.coalesce(prize_counts.c.prize_count, 0).label("prize_count"),
        )
        .join(Project, Project.id == GachaSet.project_id)
        .outerjoin(prize_counts, prize_counts.c.gacha_set_id == GachaSet.id)
        .where(Project.created_by == user_id, Project.is_solo == False)  # noqa: E712
        .order_by(
            case((GachaSet.project_id == dest.id, 0), else_=1),
            Project.created_at.desc(),
            Project.id.desc(),
            GachaSet.sort_order.asc(),
            GachaSet.id.asc(),
        )
    )).all()
    return [{
        "id": sid,
        "name": name,
        "project_id": pid,
        "project_name": pname,
        "draw_mode": draw_mode,
        "prize_count": int(prize_count or 0),
    } for sid, name, pid, pname, draw_mode, prize_count in rows]


async def _move(db: AsyncSession, gs: GachaSet, dest_id: int) -> None:
    """検証済みの単体のガチャ gs を dest_id のイベントへ移す。ガチャ・メンバーの id は変えない。"""
    solo = gs.project_id
    # 景品と天井の決まりが、隠れたイベントに残る等級（分ける前の残り）を指していれば、このガチャの等級にする
    for p in gs.prizes:
        p.tag_id = await tag_for_set(db, solo, gs.id, p.tag_id)
    gs.pity_rules = await rules_for_set(db, solo, gs.id, gs.pity_rules)
    await db.flush()
    # 隠れたイベント（検証済み・ガチャはこの 1 個だけ）に付く行だけを付け替える。ほかのイベントの行は条件に入らない
    await db.execute(update(PrizeTag).where(PrizeTag.project_id == solo, PrizeTag.gacha_set_id == gs.id).values(project_id=dest_id))
    for model in (Target, Distribution, GachaDrawLog):
        await db.execute(update(model).where(model.project_id == solo).values(project_id=dest_id))
    top = await db.scalar(select(func.max(GachaSet.sort_order)).where(GachaSet.project_id == dest_id))
    new_order = (-1 if top is None else top) + 1
    r = await db.execute(
        update(GachaSet).where(GachaSet.id == gs.id, GachaSet.project_id == solo)
        .values(project_id=dest_id, status=GachaSetStatus.DRAFT.value, sort_order=new_order)
    )
    if r.rowcount != 1:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="ガチャが途中で変わりました。もう一度お試しください")
    # SQL で書いた後の値を、同じ取引で使う物にも映す（expire_on_commit=False のため、置いたままの古い値を読まないように）
    gs.project_id, gs.status, gs.sort_order = dest_id, GachaSetStatus.DRAFT.value, new_order


async def import_sets(db: AsyncSession, user_id: int, dest_id: int, items) -> Tuple[List[GachaSet], List[str]]:
    """items（gacha_set_id・mode）を dest_id のイベントへ取り込む。返り値は 作った・移したガチャ と 足した等級の名前。"""
    try:
        dest = await owned_event(db, user_id, dest_id)
        ids = [it.gacha_set_id for it in items]
        # 自分のガチャの行だけを、id の順にロックする（他人の行はロックしない。同時の取り込みどうしで順が揃う）
        loaded = {gs.id: gs for gs in (await db.scalars(
            select(GachaSet).join(Project, Project.id == GachaSet.project_id)
            .where(GachaSet.id.in_(ids), Project.created_by == user_id)
            .order_by(GachaSet.id).with_for_update(of=GachaSet)
            .execution_options(populate_existing=True)
        )).all()}
        plan = []
        for it in items:
            gs = loaded.get(it.gacha_set_id)
            if gs is None or gs.project.created_by != user_id:
                raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="ガチャが見つかりません")
            if gs.project_id == dest.id:
                raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail=f"「{gs.name}」は既にこのイベントのガチャです")
            if it.mode == "move" and gs.project.is_solo:
                # 隠れたイベントの行を FOR UPDATE でロックする。PostgreSQL では、そこへ行を入れる要求（メンバー・受け取り・
                # 直した記録・2 個目のガチャ。どれも projects を FOR KEY SHARE で参照する）が移し終わるまで待つ
                await db.execute(select(Project.id).where(Project.id == gs.project_id).with_for_update())
            if it.mode == "move" and not (gs.project.is_solo and await db.scalar(
                    select(func.count(GachaSet.id)).where(GachaSet.project_id == gs.project_id)) == 1):
                raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail=f"「{gs.name}」は単体のガチャではないため移動できません")
            plan.append((gs, it.mode))

        have = await _event_tag_names(db, dest.id)
        names = await _set_tag_names(db, [gs.id for gs, _ in plan])
        added: List[str] = []
        out_ids: List[int] = []
        for gs, mode in plan:
            added += [n for n in names.get(gs.id, []) if n not in have and n not in added]
            if mode == "copy":
                out_ids.append((await copy_loaded_set_across(db, gs, dest.id, user_id)).id)
            else:
                await _move(db, gs, dest.id)
                out_ids.append(gs.id)
        await db.commit()
    except BaseException:
        await db.rollback()
        raise

    sets = {s.id: s for s in (await db.scalars(
        select(GachaSet).options(selectinload(GachaSet.prizes).selectinload(GachaPrize.file),
                                 selectinload(GachaSet.prizes).selectinload(GachaPrize.tag))
        .where(GachaSet.id.in_(out_ids)).execution_options(populate_existing=True)
    )).all()}
    counts = await roll_store.set_roll_counts(db, out_ids)
    drawn = await roll_store.sets_with_rolls(db, out_ids)
    for s in sets.values():
        s._roll_count = counts.get(s.id, 0)
        s._has_rolls = s.id in drawn
    return [sets[i] for i in out_ids], added
