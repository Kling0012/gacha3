"""配信者全体のリスナー（人、D1・D2）。利用者 2026-11-21 20:03 の設計案どおり。

- 一覧・詳細（参加したイベント・pt は全部とイベントごと）・名前を変える・アーカイブ／戻す。
- まとめる: 配信者が選んだときだけ（名前で勝手にまとめない）。参加の記録とリンクはそのまま。
- 人ごとの受け取りリンク（D2）: /dl/all/{token}。有効な参加のリンクをまとめて見せる（各イベントのリンクは変えない）。
"""
from datetime import date, datetime, time, timedelta, timezone
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Query, status
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field, field_validator, model_validator
from sqlalchemy import case, func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.database import get_db
from app.models.gacha import GachaDraw, GachaSet
from app.services import pt_balance, roll_store
from app.models.listener import Listener, ListenerPtEntry
from app.models.project import Project
from app.models.target import Target
from app.models.user import User
from app.routers.auth import get_current_user
from app.schemas.target import DiscordForTarget
from app.services.names import name_key
from app.services.listeners import add_listener, ensure_listener_name_free, merge_listeners, rename_listener
from app.services.target import get_target_prize_stats
from app.utils.short_code import share_path

router = APIRouter()


async def _mine(db: AsyncSession, user: User, lid: int) -> Listener:
    lis = await db.get(Listener, lid)
    if lis is None or lis.owner_id != user.id:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="メンバーが見つかりません")
    return lis


async def _pt_by_target(db: AsyncSession, tids: list) -> dict:
    if not tids:
        return {}
    L = roll_store.lines()
    rows = await db.execute(select(L.c.target_id, func.coalesce(func.sum(L.c.pt_spent), 0)).where(L.c.target_id.in_(tids)).group_by(L.c.target_id))
    return {t: int(v) for t, v in rows.all()}


def _person_url(lis: Listener) -> str:
    return f"/dl/all/{lis.dl_token}"


@router.get("/listeners")
async def list_listeners(
    include_archived: bool = False,
    q: Optional[str] = None,
    sort: str = "id",
    project_id: Optional[int] = None,
    page: Optional[int] = Query(None, ge=1),
    page_size: int = Query(50, ge=1, le=100),
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """配信者の人の一覧。project_ids は有効な参加のイベント、total_pt_spent は全部のイベントの合計。"""
    listener_query = select(Listener).where(Listener.owner_id == user.id)
    if not include_archived:
        listener_query = listener_query.where(Listener.is_archived == False)  # noqa: E712
    if q and q.strip():
        listener_query = listener_query.where(Listener.name.ilike(f"%{q.strip()}%"))
    if project_id is not None:
        joined_target = select(Target.id).where(
            Target.listener_id == Listener.id,
            Target.project_id == project_id,
            Target.is_archived == False,  # noqa: E712
        )
        listener_query = listener_query.where(joined_target.exists())

    roll_lines = roll_store.lines(cols=("gacha_set_id", "target_id", "rolled_at"))
    last_drawn_stats = (
        select(
            Target.listener_id.label("listener_id"),
            func.max(roll_lines.c.rolled_at).label("last_drawn_at"),
        )
        .select_from(Target)
        .join(roll_lines, roll_lines.c.target_id == Target.id)
        .join(GachaSet, GachaSet.id == roll_lines.c.gacha_set_id)
        .where(Target.listener_id.in_(select(Listener.id).where(Listener.owner_id == user.id)))
        .group_by(Target.listener_id)
        .subquery()
    )
    last_drawn_rows = (await db.execute(
        select(last_drawn_stats.c.listener_id, last_drawn_stats.c.last_drawn_at)
    )).all()
    last_drawn_by = {listener_id: last_drawn_at for listener_id, last_drawn_at in last_drawn_rows}
    listener_query = listener_query.outerjoin(
        last_drawn_stats, last_drawn_stats.c.listener_id == Listener.id
    )
    if sort == "last_drawn":
        listener_query = listener_query.order_by(last_drawn_stats.c.last_drawn_at.desc().nulls_last())
    elif sort == "pt_balance":
        balance_stats = (
            select(
                ListenerPtEntry.listener_id.label("listener_id"),
                func.coalesce(func.sum(ListenerPtEntry.pt), 0).label("balance"),
            )
            .outerjoin(GachaDraw, GachaDraw.id == ListenerPtEntry.draw_id)
            .where(or_(ListenerPtEntry.draw_id.is_(None), GachaDraw.voided_at.is_(None)))
            .group_by(ListenerPtEntry.listener_id)
            .subquery()
        )
        listener_query = listener_query.outerjoin(
            balance_stats, balance_stats.c.listener_id == Listener.id
        ).order_by(func.coalesce(balance_stats.c.balance, 0).desc(), Listener.id.asc())  # 記録の無い人は 0 pt（#520）
    elif sort == "name":
        listener_query = listener_query.order_by(Listener.name_key, Listener.id)
    else:
        listener_query = listener_query.order_by(Listener.id)

    total = int(await db.scalar(select(func.count()).select_from(listener_query.subquery())) or 0)
    if page is not None:
        listener_query = listener_query.offset((page - 1) * page_size).limit(page_size)
    people = (await db.scalars(listener_query)).all()
    joined: dict = {}
    tids_by: dict = {}
    if people:
        rows = (await db.execute(select(Target.listener_id, Target.project_id, Target.id, Target.is_archived).where(
            Target.listener_id.in_([p.id for p in people])))).all()
        for lid, pid, tid, arch in rows:
            tids_by.setdefault(lid, []).append(tid)
            if not arch:
                joined.setdefault(lid, []).append(pid)
    pt = await _pt_by_target(db, [t for v in tids_by.values() for t in v])
    bal = await pt_balance.balances(db, [p.id for p in people])
    from app.services.discord_guilds import channels_of
    chans = await channels_of(db, [p.id for p in people])
    items = [{
        "id": p.id, "name": p.name, "is_archived": p.is_archived, "discord_channel_id": _first_channel(chans.get(p.id)),
        "project_ids": sorted(joined.get(p.id, [])), "total_pt_spent": sum(pt.get(t, 0) for t in tids_by.get(p.id, [])),
        "pt_balance": bal.get(p.id, 0),
        "last_drawn_at": last_drawn_by.get(p.id),
    } for p in people]
    return {"items": items, "total": total}


class ListenerIdsBody(BaseModel):
    ids: list[int] = Field(..., min_length=1)


@router.post("/listeners/bulk-archive")
async def bulk_archive_listeners(
    data: ListenerIdsBody,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    now = datetime.now(timezone.utc)
    people = (await db.scalars(
        select(Listener).where(Listener.owner_id == user.id, Listener.id.in_(data.ids))
    )).all()
    for listener in people:
        listener.is_archived = True
        listener.archived_at = now
    await db.commit()
    return {"processed": [listener.id for listener in people]}


def _first_channel(by_guild) -> Optional[str]:
    """名簿の目印用: どれかのサーバーに送り先があればそのチャンネル。"""
    return next(iter(by_guild.values())).channel_id if by_guild else None


class ListenerCreate(BaseModel):
    name: str = Field(..., min_length=1, max_length=255)
    discord: Optional[DiscordForTarget] = None  # Bot をつないだ配信者だけ。無ければ送り先を付けない


@router.post("/listeners", status_code=status.HTTP_201_CREATED)
async def create_listener(data: ListenerCreate, user: User = Depends(get_current_user), db: AsyncSession = Depends(get_db)):
    """共通の名簿に人を足す（利用者 2026-11-22 16:29）。どのイベントにも参加させない。同じ名前の人がいれば止める。"""
    await ensure_listener_name_free(db, user.id, data.name)  # チャンネルを作る前に確かめる
    channel_id = guild_id = None
    if data.discord is not None:
        from app.routers.discord_bot import channel_for
        channel_id, guild_id = await channel_for(db, user, data.name, data.discord)
    lis = await add_listener(db, user.id, data.name)
    if channel_id:
        from app.services.discord_guilds import set_channel
        await set_channel(db, lis.id, guild_id, channel_id)
    await db.commit()
    return {"id": lis.id, "name": lis.name, "is_archived": False, "discord_channel_id": channel_id,
            "project_ids": [], "total_pt_spent": 0, "pt_balance": 0}


@router.get("/listeners/{lid}")
async def get_listener(lid: int, user: User = Depends(get_current_user), db: AsyncSession = Depends(get_db)):
    lis = await _mine(db, user, lid)
    rows = (await db.execute(select(Target, Project.name).join(Project, Project.id == Target.project_id)
                             .where(Target.listener_id == lis.id).order_by(Target.created_at.desc()))).all()
    pt = await _pt_by_target(db, [t.id for t, _ in rows])
    parts = []
    for t, pname in rows:
        st = await get_target_prize_stats(db, t.id)
        parts.append({"target_id": t.id, "project_id": t.project_id, "project_name": pname, "is_archived": t.is_archived,
                      "dl_url": None if t.is_archived else f"/dl/{t.dl_token}",
                      "share_url": None if t.is_archived else share_path(t.short_code), "prize_count": st["prize_count"],
                      "total_pt_spent": pt.get(t.id, 0), "created_at": t.created_at})
    from app.services.discord_guilds import channels_of
    return {"id": lis.id, "name": lis.name, "is_archived": lis.is_archived, "discord_channel_id": _first_channel((await channels_of(db, [lis.id])).get(lis.id)),
            "dl_url": None if lis.is_archived else _person_url(lis),
            "share_url": None if lis.is_archived else share_path(lis.short_code),
            "total_pt_spent": sum(x["total_pt_spent"] for x in parts),
            "pt_balance": await pt_balance.balance(db, lis.id), "participations": parts}


@router.post("/listeners/{lid}/rotate-token")
async def rotate_listener_token(lid: int, user: User = Depends(get_current_user), db: AsyncSession = Depends(get_db)):
    """人ごとの受け取りリンクを作り直す。前の /dl/all/{token} と短いリンクは使えなくなる。"""
    lis = await _mine(db, user, lid)
    if lis.is_archived:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="アーカイブしたメンバーの受け取りリンクは作り直せません")
    lis.rotate_dl_token()
    await db.commit()
    await db.refresh(lis)
    return {"id": lis.id, "dl_url": _person_url(lis), "share_url": share_path(lis.short_code)}


class RenameBody(BaseModel):
    name: str = Field(..., min_length=1, max_length=255)


@router.patch("/listeners/{lid}")
async def rename(lid: int, data: RenameBody, user: User = Depends(get_current_user), db: AsyncSession = Depends(get_db)):
    lis = await _mine(db, user, lid)
    if lis.is_archived:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="アーカイブしたメンバーの名前は変えられません")
    await rename_listener(db, lis, data.name)
    await db.commit()
    return {"id": lis.id, "name": lis.name}


class MergeBody(BaseModel):
    other_id: int


@router.post("/listeners/{lid}/merge")
async def merge(lid: int, data: MergeBody, user: User = Depends(get_current_user), db: AsyncSession = Depends(get_db)):
    """other を lid にまとめる（配信者が選んだときだけ）。other はアーカイブになり、参加の記録とリンクはそのまま lid に付く。"""
    keep, other = await _mine(db, user, lid), await _mine(db, user, data.other_id)
    if keep.is_archived:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="アーカイブしたメンバーにはまとめられません")
    await merge_listeners(db, keep, other)
    await db.commit()
    return {"id": keep.id, "merged": other.id}


@router.post("/listeners/{lid}/archive")
async def archive(lid: int, user: User = Depends(get_current_user), db: AsyncSession = Depends(get_db)):
    """人をアーカイブ: 名前欄の検索に出なくなり、名前が空く。各イベントの参加（リンク）はそのまま（設計案 4 章）。"""
    lis = await _mine(db, user, lid)
    lis.is_archived, lis.archived_at = True, datetime.now(timezone.utc)
    await db.commit()
    return {"id": lis.id, "is_archived": True}


@router.post("/listeners/{lid}/restore")
async def restore(lid: int, user: User = Depends(get_current_user), db: AsyncSession = Depends(get_db)):
    lis = await _mine(db, user, lid)
    await ensure_listener_name_free(db, lis.owner_id, lis.name, exclude_id=lis.id)
    lis.is_archived, lis.archived_at = False, None
    await db.commit()
    return {"id": lis.id, "is_archived": False}


class PtEntryBody(BaseModel):
    occurred_at: Optional[datetime] = None  # 無ければ今
    pt: int = Field(..., ge=-10_000_000, le=10_000_000)  # 負は消費（残高を 0 にする所まで）
    memo: Optional[str] = Field(None, max_length=200)

    @field_validator("pt")
    @classmethod
    def _not_zero(cls, v: int) -> int:
        if v == 0:
            raise ValueError("0 pt は登録できません")
        return v


def _entry(e: ListenerPtEntry, voided: bool = False) -> dict:
    return {"id": e.id, "occurred_at": e.occurred_at, "pt": e.pt, "memo": e.memo, "draw_id": e.draw_id, "voided": voided}


def _at(v: Optional[datetime]) -> datetime:
    at = v or datetime.now(timezone.utc)
    return at if at.tzinfo else at.replace(tzinfo=timezone.utc)


async def _apply(db: AsyncSession, e: ListenerPtEntry, data: PtEntryBody, *, keep_pt: bool = False) -> int:
    """記録に入れる。消費（負）は残高を 0 にする所までに抑え、足りない分を返す（止めない、利用者 21:39）。
    keep_pt は取り消した回の自動の消費の行: pt は変えられず、残高までに抑える決まりも当てない（#608）。"""
    short = 0
    pt = data.pt
    if keep_pt:
        if pt != e.pt:
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST,
                                detail="取り消した回の自動の消費なので、pt は変えられません。メモだけ直せます。")
    elif pt < 0:
        cap = max(await pt_balance.balance(db, e.listener_id, exclude_entry=e.id), 0)
        short, pt = max(-pt - cap, 0), -min(-pt, cap)
    e.occurred_at = _at(data.occurred_at)
    e.pt = pt
    e.memo = (data.memo or "").strip() or None
    return short


async def _my_entry(db: AsyncSession, lis: Listener, eid: int) -> ListenerPtEntry:
    e = await db.get(ListenerPtEntry, eid)
    if e is None or e.listener_id != lis.id:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="pt の記録が見つかりません")
    return e


@router.get("/listeners/{lid}/pt-entries")
async def list_pt_entries(lid: int, user: User = Depends(get_current_user), db: AsyncSession = Depends(get_db)):
    """メンバーに登録した pt（新しい順）。引いた分は含めない。"""
    lis = await _mine(db, user, lid)
    rows = (await db.execute(select(ListenerPtEntry, GachaDraw.voided_at.isnot(None))
                             .outerjoin(GachaDraw, GachaDraw.id == ListenerPtEntry.draw_id)
                             .where(ListenerPtEntry.listener_id == lis.id)
                             .order_by(ListenerPtEntry.occurred_at.desc(), ListenerPtEntry.id.desc()))).all()
    return {"items": [_entry(e, bool(v)) for e, v in rows], "balance": await pt_balance.balance(db, lis.id)}


@router.post("/listeners/{lid}/pt-entries", status_code=status.HTTP_201_CREATED)
async def add_pt_entry(lid: int, data: PtEntryBody, user: User = Depends(get_current_user), db: AsyncSession = Depends(get_db)):
    lis = await _mine(db, user, lid)
    e = ListenerPtEntry(listener_id=lis.id, owner_id=user.id)
    short = await _apply(db, e, data)
    if e.pt == 0:  # 残高が 0 で消費できる分が無い
        return JSONResponse(status_code=status.HTTP_200_OK, content={"id": None, "pt": 0, "short": short})
    db.add(e)
    await db.commit()
    return {**_entry(e), "short": short}


@router.put("/listeners/{lid}/pt-entries/{eid}")
async def edit_pt_entry(lid: int, eid: int, data: PtEntryBody, user: User = Depends(get_current_user), db: AsyncSession = Depends(get_db)):
    e = await _my_entry(db, await _mine(db, user, lid), eid)
    voided = e.draw_id is not None and bool(await db.scalar(
        select(GachaDraw.voided_at.isnot(None)).where(GachaDraw.id == e.draw_id)))
    short = await _apply(db, e, data, keep_pt=voided)
    if e.pt == 0:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="残高が 0 pt なので消費できません")
    await db.commit()
    return {**_entry(e, voided), "short": short}


@router.delete("/listeners/{lid}/pt-entries/{eid}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_pt_entry(lid: int, eid: int, user: User = Depends(get_current_user), db: AsyncSession = Depends(get_db)):
    await db.delete(await _my_entry(db, await _mine(db, user, lid), eid))
    await db.commit()


class PtBulkBody(BaseModel):
    text: Optional[str] = Field(None, max_length=50_000)
    listener_ids: Optional[list[int]] = Field(None, min_length=1)
    pt: Optional[int] = Field(None, ge=-10_000_000, le=10_000_000)
    occurred_at: Optional[datetime] = None  # 無ければ今
    memo: Optional[str] = Field(None, max_length=200)  # 全部の行に同じ物

    @model_validator(mode="after")
    def _one_source(self):
        if (self.text is None) == (self.listener_ids is None):
            raise ValueError("text か listener_ids のどちらか一方を指定してください")
        return self


    @field_validator("pt")
    @classmethod
    def _not_zero(cls, value: Optional[int]) -> Optional[int]:
        if value == 0:
            raise ValueError("0 pt は登録できません")
        return value


@router.post("/listeners/pt-bulk")
async def add_pt_bulk(data: PtBulkBody, user: User = Depends(get_current_user), db: AsyncSession = Depends(get_db)):
    """まとめて登録（A-3 (2)）: 1 行「名前 pt」。名前は検索と同じ比べ方で今のメンバーに当てる（作らない）。
    「名前 -pt」は消費（残高を 0 にする所まで）。当たらない行は登録せず、行ごとに返す。"""
    at, memo = _at(data.occurred_at), (data.memo or "").strip() or None
    added, short, errors = [], [], []
    if data.listener_ids is not None:
        if data.pt is None:
            raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail="pt を指定してください")
        people = (await db.scalars(select(Listener).where(
            Listener.owner_id == user.id, Listener.id.in_(data.listener_ids), Listener.is_archived == False  # noqa: E712
        ))).all()
        people_by_id = {person.id: person for person in people}
        added = []
        for listener_id in data.listener_ids:
            person = people_by_id.get(listener_id)
            if person is None:
                errors.append({"listener_id": listener_id, "reason": "メンバーが見つかりません"})
            elif data.pt >= 0:
                entry = ListenerPtEntry(
                    listener_id=person.id, owner_id=user.id, occurred_at=at,
                    pt=data.pt, memo=memo,
                )
                db.add(entry)
                await db.flush()
                added.append({"listener_id": person.id, "name": person.name, "pt": entry.pt})
            else:
                entry, short_line = await pt_balance.consume(
                    db, person.id, user.id, -data.pt, at=at, memo=memo
                )
                if entry is not None:
                    added.append({"listener_id": person.id, "name": person.name, "pt": entry.pt})
                if short_line:
                    short.append({"listener_id": person.id, "name": person.name, "short": short_line})
        await db.commit()
        return {"added": added, "short": short, "errors": errors}


    """まとめて登録（A-3 (2)）: 1 行「名前 pt」。名前は検索と同じ比べ方で今のメンバーに当てる（作らない）。
    「名前 -pt」は消費（残高を 0 にする所まで）。当たらない行は登録せず、行ごとに返す。"""
    people = (await db.scalars(select(Listener).where(Listener.owner_id == user.id, Listener.is_archived == False))).all()  # noqa: E712
    by_key: dict = {}
    for p in people:
        by_key.setdefault(p.name_key, []).append(p)
    at, memo = _at(data.occurred_at), (data.memo or "").strip() or None
    added, short, errors = [], [], []
    for no, raw in enumerate(data.text.splitlines(), 1):
        if not raw.strip():
            continue
        got = pt_balance.parse_line(raw)
        hit = by_key.get(name_key(got[0]), []) if got else []
        if not got:
            errors.append({"line": no, "text": raw.strip(), "reason": "名前と pt が読めません"})
        elif len(hit) != 1:
            errors.append({"line": no, "text": raw.strip(), "reason": "メンバーが見つかりません" if not hit else "同じ名前のメンバーが複数います"})
        elif got[1] > 0:
            db.add(ListenerPtEntry(listener_id=hit[0].id, owner_id=user.id, occurred_at=at, pt=got[1], memo=memo))
            await db.flush()
            added.append({"listener_id": hit[0].id, "name": hit[0].name, "pt": got[1]})
        else:
            e, s = await pt_balance.consume(db, hit[0].id, user.id, -got[1], at=at, memo=memo)
            if e is not None:
                added.append({"listener_id": hit[0].id, "name": hit[0].name, "pt": e.pt})
            if s:
                short.append({"listener_id": hit[0].id, "name": hit[0].name, "short": s})
    await db.commit()
    return {"added": added, "short": short, "errors": errors}


@router.get("/pt-entries")
async def list_all_pt_entries(
    listener_id: Optional[int] = None,
    project_id: Optional[int] = None,
    date_from: Optional[date] = None,
    date_to: Optional[date] = None,
    page: int = Query(1, ge=1),
    page_size: int = Query(50, ge=1, le=100),
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    filters = [ListenerPtEntry.owner_id == user.id]
    if listener_id is not None:
        filters.append(ListenerPtEntry.listener_id == listener_id)
    if project_id is not None:
        filters.append(select(Target.id).where(
            Target.listener_id == ListenerPtEntry.listener_id,
            Target.project_id == project_id,
        ).exists())
    if date_from is not None:
        filters.append(ListenerPtEntry.occurred_at >= datetime.combine(date_from, time.min, timezone.utc))
    if date_to is not None:
        end = datetime.combine(date_to + timedelta(days=1), time.min, timezone.utc)
        filters.append(ListenerPtEntry.occurred_at < end)

    query = (select(ListenerPtEntry, GachaDraw.voided_at.isnot(None))
             .outerjoin(GachaDraw, GachaDraw.id == ListenerPtEntry.draw_id)
             .where(*filters)
             .order_by(ListenerPtEntry.occurred_at.desc(), ListenerPtEntry.id.desc()))
    rows = (await db.execute(query.offset((page - 1) * page_size).limit(page_size))).all()
    totals = (await db.execute(select(
        func.coalesce(func.sum(case((ListenerPtEntry.pt > 0, ListenerPtEntry.pt), else_=0)), 0),
        func.coalesce(func.sum(case((ListenerPtEntry.pt < 0, ListenerPtEntry.pt), else_=0)), 0),
    ).select_from(ListenerPtEntry).outerjoin(GachaDraw, GachaDraw.id == ListenerPtEntry.draw_id)
        .where(*filters, pt_balance.counted()))).one()  # 合計は残高と同じく、取り消した引きの消費を数えない（#606）
    return {
        "items": [_entry(entry, bool(voided)) for entry, voided in rows],
        "total": int(totals[0] or 0) + int(totals[1] or 0),
        "total_added": int(totals[0] or 0),
        "total_used": abs(int(totals[1] or 0)),
    }


@router.get("/dl-all/{token}")
async def person_links(token: str, db: AsyncSession = Depends(get_db)):
    """人ごとの受け取りリンク（D2、ログイン不要）: その人の有効な参加の受け取りリンクを並べる。"""
    lis = await db.scalar(select(Listener).where(Listener.dl_token == token, Listener.is_archived.is_(False)))
    if lis is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="無効なダウンロードリンクです")
    owner = await db.get(User, lis.owner_id)
    rows = (await db.execute(select(Target, Project.name).join(Project, Project.id == Target.project_id)
                             .where(Target.listener_id == lis.id, Target.is_archived == False)  # noqa: E712
                             .order_by(Target.created_at.desc()))).all()
    from app.services.receive_page import page_extras
    extras = await page_extras(db, owner)
    return {**extras, "name": lis.name, "streamer_name": owner.username if owner else None, "links": [
        {"id": t.id, "project_name": pname, "streamer_name": owner.username if owner else None, "target_name": t.name,
         "file_count": None, "dl_url": f"/dl/{t.dl_token}", "status": "ok"} for t, pname in rows]}
