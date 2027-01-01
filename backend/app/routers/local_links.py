"""端末（ログイン無し）で引いた結果から、そのリスナーの受け取りリンクを出す（#107）。

端末ごとに 1 つのイベント（Project.local_key）にまとめ、ガチャ・景品・等級・リスナーは名前で見つけるか作る。
同じ端末の同じ引き（Draw.local_id）は二度入れない。送られるのは押したリスナーの、そのガチャの記録だけ。
ログインなしでも出せる（#389）。その時の持ち主は端末ごとのゲストで、期限・容量・回数の上限は services/guest_links.py。
ログインした後に /claim で、その端末のゲストの持ち物を自分のアカウントへ移せる。
"""
from datetime import datetime, timezone
from typing import Iterable, List, Optional

from fastapi import APIRouter, Depends, HTTPException, Request, Response, status
from pydantic import BaseModel, Field, model_validator
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.database import get_db
from app.models.file import File
from app.models.gacha import GachaDraw, GachaPrize, GachaSet, GachaSetStatus
from app.services import guest_links, roll_store
from app.models.prize_tag import PrizeTag
from app.models.project import Project
from app.models.target import Target
from app.models.user import User
from app.routers.auth import COOKIE_NAME, get_current_user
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


MAX_RESULTS_PER_DRAW = 1000
MAX_TOTAL_RESULTS = 10000


class LocalDraw(BaseModel):
    local_id: str = Field(..., min_length=1, max_length=64)
    at: Optional[datetime] = None
    kind: str = Field("count", pattern="^(count|pt|comp)$")
    pt_spent: int = Field(0, ge=0)
    results: List[LocalResult] = Field(..., max_length=MAX_RESULTS_PER_DRAW)


class LocalLinkRequest(BaseModel):
    device_key: str = Field(..., min_length=8, max_length=64, pattern=r"^[A-Za-z0-9_-]+$")
    gacha_name: str = Field(..., min_length=1, max_length=255)
    listener_name: str = Field(..., min_length=1, max_length=255)
    draws: List[LocalDraw] = Field(..., max_length=1000)
    # 画面がログインしていないと分かっている時だけ真（#389）。偽でログインの印が無ければ今まで通り 401（切れた cookie を黙ってゲストにしない）
    guest: bool = False

    @model_validator(mode="after")
    def check_total_results(self) -> "LocalLinkRequest":
        if sum(len(d.results) for d in self.draws) > MAX_TOTAL_RESULTS:
            raise ValueError(f"total results across draws must not exceed {MAX_TOTAL_RESULTS}")
        return self


def _unseen_draws(draws: List[LocalDraw], seen: set[str]) -> List[LocalDraw]:
    pending: List[LocalDraw] = []
    known = set(seen)
    for d in sorted(draws, key=lambda x: x.at or datetime.min):
        if d.local_id in known:
            continue
        known.add(d.local_id)
        pending.append(d)
    return pending


def _estimate_guest_bytes(
    data: LocalLinkRequest,
    pending_draws: List[LocalDraw],
    *,
    has_target: bool,
    has_gacha_set: bool,
    existing_tags: Iterable[str],
    existing_prizes: Iterable[tuple[str, bool]],
) -> int:
    estimated = 0
    if not has_target:
        estimated += guest_links.text_bytes(data.listener_name.strip())
    if not has_gacha_set:
        estimated += guest_links.text_bytes(data.gacha_name.strip())
    known_tags = set(existing_tags)
    known_prizes = set(existing_prizes)
    for d in pending_draws:
        estimated += guest_links.ROW_BYTES * len(d.results)
        for r in d.results:
            pkey = (r.name.strip(), r.is_lose)
            if pkey in known_prizes:
                continue
            known_prizes.add(pkey)
            if r.tag and not r.is_lose and r.tag.name not in known_tags:
                known_tags.add(r.tag.name)
                estimated += guest_links.text_bytes(r.tag.name)
            if not r.is_lose:
                estimated += guest_links.text_bytes(pkey[0])
            estimated += guest_links.text_bytes(pkey[0])
    return estimated


class ClaimRequest(BaseModel):
    device_key: str = Field(..., min_length=8, max_length=64, pattern=r"^[A-Za-z0-9_-]+$")


@router.post("/claim")
async def claim_device_links(data: ClaimRequest, current_user: User = Depends(get_current_user), db: AsyncSession = Depends(get_db)):
    """ログインした人が、この端末でログイン前に出した受け取りリンクを自分のアカウントへ移す（#389）。移す物が無ければ 204。"""
    project_id = await guest_links.claim(db, current_user, data.device_key)
    if project_id is None:
        return Response(status_code=status.HTTP_204_NO_CONTENT)
    return {"project_id": project_id}


async def signed_in_user(request: Request, db: AsyncSession = Depends(get_db)) -> Optional[User]:
    """ログインの印が無ければ None。印があれば今まで通り確かめる（無効なら 401）。"""
    if not request.cookies.get(COOKIE_NAME) and not request.headers.get("Authorization"):
        return None
    return await get_current_user(request, db)


@router.post("")
async def publish_local_draws(data: LocalLinkRequest, request: Request, current_user: Optional[User] = Depends(signed_in_user),
                              db: AsyncSession = Depends(get_db)):
    guest = current_user is None
    if guest and not data.guest:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="認証が必要です")
    # ゲストは端末ごとの持ち主で、目印はハッシュだけを持つ。ログインした人は今まで通り
    key = guest_links.key_hash(data.device_key) if guest else data.device_key
    owner = await guest_links.find_guest(db, key) if guest else current_user
    project = await db.scalar(select(Project).where(Project.created_by == owner.id, Project.local_key == key)) if owner else None
    # 期限の切れたリンクには足さず、新しいリンクにする（期限は延ばさない）
    target = await db.scalar(select(Target).where(Target.project_id == project.id, Target.name == data.listener_name.strip(),
                                                  Target.is_archived.is_(False), guest_links.live())) if project else None
    if guest:
        await guest_links.check_rate(request, key, new_link=target is None)

    gacha_set = await db.scalar(
        select(GachaSet).options(selectinload(GachaSet.prizes)).where(GachaSet.project_id == project.id, GachaSet.name == data.gacha_name.strip())
    ) if project else None
    # レアリティはガチャごと（2026-11-27）: このガチャのレアリティだけを名前で使い、無ければこのガチャの物として作る
    tags = {t.name: t for t in (await db.scalars(select(PrizeTag).where(PrizeTag.gacha_set_id == gacha_set.id))).all()} if gacha_set else {}
    prizes = {(p.name, p.is_lose): p for p in gacha_set.prizes} if gacha_set else {}
    seen = set((await db.scalars(select(GachaDraw.local_id).where(
        GachaDraw.gacha_set_id == gacha_set.id, GachaDraw.target_id == target.id, GachaDraw.local_id.isnot(None)))).all()) if (gacha_set and target) else set()
    pending_draws = _unseen_draws(data.draws, seen)

    if guest:
        estimated_used = _estimate_guest_bytes(
            data, pending_draws,
            has_target=target is not None, has_gacha_set=gacha_set is not None,
            existing_tags=tags.keys(), existing_prizes=prizes.keys(),
        )
        await guest_links.check_room(db, owner.id if owner else None, estimated_used)
        owner = owner or await guest_links.add_guest(db, key)
    used = 0  # ゲストが新しく預ける量（文字の UTF-8 のバイト数と記録の行）

    if project is None:
        project = Project(name="端末のガチャ", created_by=owner.id, local_key=key, is_public=False, allow_search=False)
        db.add(project)
        await db.flush()

    if target is None:
        from app.services.listeners import add_listener
        lis = await add_listener(db, owner.id, data.listener_name.strip(), check=False)  # 名前でまとめない（D1）
        target = Target(project_id=project.id, name=data.listener_name.strip(), dl_token=Target.generate_dl_token(), listener_id=lis.id,
                        expires_at=guest_links.new_expiry() if guest else None)
        db.add(target)
        await db.flush()
        used += guest_links.text_bytes(target.name)

    if gacha_set is None:
        gacha_set = GachaSet(project_id=project.id, name=data.gacha_name.strip(), draw_mode="repeatable", probability_mode="weight",
                             status=GachaSetStatus.ACTIVE.value)
        db.add(gacha_set)
        await db.flush()
        used += guest_links.text_bytes(gacha_set.name)

    async def prize_for(r: LocalResult) -> GachaPrize:
        nonlocal used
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
                used += guest_links.text_bytes(t.name)
            tag_id = t.id
        file_id = None
        if not r.is_lose:
            f = File(project_id=project.id, filename="text_entry", original_name=key[0], file_path="", file_size=0,
                     mime_type="text/plain", uploaded_by=owner.id, file_type="text", text_content=key[0])
            db.add(f)
            await db.flush()
            file_id = f.id
            used += guest_links.text_bytes(f.text_content)
        p = GachaPrize(gacha_set_id=gacha_set.id, name=key[0], weight=1, is_lose=r.is_lose, tag_id=tag_id, file_id=file_id)
        db.add(p)
        await db.flush()
        prizes[key] = p
        used += guest_links.text_bytes(p.name)
        return p

    roll_no = await roll_store.max_roll_number(db, gacha_set.id, target.id)
    added, won_files = 0, set()
    for d in pending_draws:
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
        used += guest_links.ROW_BYTES * len(rolls)
    if guest:
        try:
            await guest_links.check_room(db, owner.id, used)
        except HTTPException:
            await db.rollback()  # 上限を超える要求は何も書かない
            raise
        target.guest_bytes = (target.guest_bytes or 0) + used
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
        "expires_at": guest_links.iso(target.expires_at),
    }
