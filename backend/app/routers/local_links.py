"""端末（ログイン無し）で引いた結果から、そのリスナーの受け取りリンクを出す（#107）。

端末ごとに 1 つのプロジェクト（Project.local_key）にまとめ、ガチャ・景品・等級・リスナーは名前で見つけるか作る。
同じ端末の同じ引き（Draw.local_id）は二度入れない。送られるのは押したリスナーの、そのガチャの記録だけ。
"""
from datetime import datetime, timezone
from typing import List, Optional

from fastapi import APIRouter, Depends
from pydantic import BaseModel, Field
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.database import get_db
from app.models.file import File
from app.models.gacha import GachaDraw, GachaPrize, GachaSet, GachaSetStatus
from app.services import roll_store
from app.models.prize_tag import PrizeTag
from app.models.project import Project
from app.models.target import Target
from app.models.user import User
from app.routers.auth import get_current_user
from app.utils.short_code import share_path

router = APIRouter()


class LocalTag(BaseModel):
    name: str = Field(..., min_length=1, max_length=100)
    color: Optional[str] = Field(None, max_length=7)
    sort_order: int = 0


class LocalResult(BaseModel):
    name: str = Field(..., min_length=1, max_length=255)
    is_lose: bool = False
    is_pity: bool = False
    tag: Optional[LocalTag] = None


class LocalDraw(BaseModel):
    local_id: str = Field(..., min_length=1, max_length=64)
    at: Optional[datetime] = None
    kind: str = Field("count", pattern="^(count|pt|comp)$")
    pt_spent: int = Field(0, ge=0)
    results: List[LocalResult] = Field(...)


class LocalLinkRequest(BaseModel):
    device_key: str = Field(..., min_length=8, max_length=64, pattern=r"^[A-Za-z0-9_-]+$")
    gacha_name: str = Field(..., min_length=1, max_length=255)
    listener_name: str = Field(..., min_length=1, max_length=255)
    draws: List[LocalDraw] = Field(..., max_length=1000)


@router.post("")
async def publish_local_draws(data: LocalLinkRequest, current_user: User = Depends(get_current_user), db: AsyncSession = Depends(get_db)):
    project = await db.scalar(select(Project).where(Project.created_by == current_user.id, Project.local_key == data.device_key))
    if project is None:
        project = Project(name="端末のガチャ", created_by=current_user.id, local_key=data.device_key, is_public=False, allow_search=False)
        db.add(project)
        await db.flush()

    target = await db.scalar(select(Target).where(Target.project_id == project.id, Target.name == data.listener_name.strip(), Target.is_archived.is_(False)))
    if target is None:
        from app.services.listeners import add_listener
        lis = await add_listener(db, current_user.id, data.listener_name.strip(), check=False)  # 名前でまとめない（D1）
        target = Target(project_id=project.id, name=data.listener_name.strip(), dl_token=Target.generate_dl_token(), listener_id=lis.id)
        db.add(target)
        await db.flush()

    gacha_set = await db.scalar(
        select(GachaSet).options(selectinload(GachaSet.prizes)).where(GachaSet.project_id == project.id, GachaSet.name == data.gacha_name.strip())
    )
    if gacha_set is None:
        gacha_set = GachaSet(project_id=project.id, name=data.gacha_name.strip(), draw_mode="repeatable", probability_mode="weight",
                             status=GachaSetStatus.ACTIVE.value)
        db.add(gacha_set)
        await db.flush()
        await db.refresh(gacha_set, attribute_names=["prizes"])

    # レアリティはガチャごと（2026-11-27）: このガチャのレアリティだけを名前で使い、無ければこのガチャの物として作る
    tags = {t.name: t for t in (await db.scalars(select(PrizeTag).where(PrizeTag.gacha_set_id == gacha_set.id))).all()}
    prizes = {(p.name, p.is_lose): p for p in gacha_set.prizes}

    async def prize_for(r: LocalResult) -> GachaPrize:
        key = (r.name.strip(), r.is_lose)
        if key in prizes:
            return prizes[key]
        tag_id = None
        if r.tag and not r.is_lose:
            t = tags.get(r.tag.name)
            if t is None:
                t = PrizeTag(project_id=project.id, gacha_set_id=gacha_set.id, name=r.tag.name, color=r.tag.color, sort_order=r.tag.sort_order)
                db.add(t)
                await db.flush()
                tags[t.name] = t
            tag_id = t.id
        file_id = None
        if not r.is_lose:
            f = File(project_id=project.id, filename="text_entry", original_name=key[0], file_path="", file_size=0,
                     mime_type="text/plain", uploaded_by=current_user.id, file_type="text", text_content=key[0])
            db.add(f)
            await db.flush()
            file_id = f.id
        p = GachaPrize(gacha_set_id=gacha_set.id, name=key[0], weight=1, is_lose=r.is_lose, tag_id=tag_id, file_id=file_id)
        db.add(p)
        await db.flush()
        prizes[key] = p
        return p

    seen = set((await db.scalars(select(GachaDraw.local_id).where(
        GachaDraw.gacha_set_id == gacha_set.id, GachaDraw.target_id == target.id, GachaDraw.local_id.isnot(None)))).all())
    roll_no = await roll_store.max_roll_number(db, gacha_set.id, target.id)
    added, won_files = 0, set()
    for d in sorted(data.draws, key=lambda x: x.at or datetime.min):
        if d.local_id in seen:
            continue
        seen.add(d.local_id)
        draw = GachaDraw(gacha_set_id=gacha_set.id, target_id=target.id, kind=d.kind, local_id=d.local_id,
                         created_at=d.at if d.at is not None else datetime.now(timezone.utc))
        db.add(draw)
        await db.flush()
        rolls = []
        for r in d.results:
            p = await prize_for(r)
            roll_no += 1
            rolls.append(dict(gacha_prize_id=p.id, roll_number=roll_no, is_pity=r.is_pity, is_free_draw=False,
                              is_comp=d.kind == "comp", pt_spent=d.pt_spent if not rolls else 0))
            if p.file_id:
                won_files.add(p.file_id)
        await roll_store.write_draw(db, gacha_set_id=gacha_set.id, target_id=target.id, rolls=rolls, draw=draw)
        added += 1
    await db.commit()

    if won_files:
        from app.services.gacha_engine import sync_target_distribution
        await sync_target_distribution(db=db, target_id=target.id, project_id=project.id, file_ids=sorted(won_files), gacha_set_id=gacha_set.id)

    return {
        "project_id": project.id,
        "target_id": target.id,
        "added": added,
        "dl_url": f"/dl/{target.dl_token}",
        "share_url": share_path(target.short_code),
    }
