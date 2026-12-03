"""ウォッチパーティー（2026-11-22 C-9）。配信者が始める・止める口と、見る人の公開の口（ログイン不要）。"""
import json

from fastapi import APIRouter, Depends, HTTPException, Request, status
from fastapi.responses import StreamingResponse
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.database import get_db
from app.middleware.rate_limit import record_short_link_failure, short_link_blocked
from app.models.project import Project
from app.models.user import User
from app.routers.auth import get_current_user
from app.services import watch
from app.services.project import is_project_owner

router = APIRouter()


class WatchBody(BaseModel):
    """on: 流すか。renew: URL を作り直す（古い URL は使えなくなる）。"""
    on: bool
    renew: bool = False


def _out(p: Project) -> dict:
    return {"on": bool(p.watch_on), "code": p.watch_code}


async def _owned(db: AsyncSession, user: User, pid: int) -> Project:
    if not await is_project_owner(db, user.id, pid):
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="この操作にはイベントオーナー権限が必要です")
    p = await db.get(Project, pid)
    if p is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="イベントが見つかりません")
    return p


@router.get("/projects/{pid}/watch")
async def get_watch(pid: int, user: User = Depends(get_current_user), db: AsyncSession = Depends(get_db)):
    return _out(await _owned(db, user, pid))


@router.put("/projects/{pid}/watch")
async def save_watch(pid: int, data: WatchBody, user: User = Depends(get_current_user), db: AsyncSession = Depends(get_db)):
    """始める（前の URL があれば使い回す）・止める・作り直す。止めた・作り直した URL の見る人には終わりを送る。"""
    p = await _owned(db, user, pid)
    old, was_on = p.watch_code, bool(p.watch_on)
    if data.renew or (data.on and not p.watch_code):
        p.watch_code = watch.new_code()
    p.watch_on = data.on
    await db.commit()
    if old and was_on and (not data.on or p.watch_code != old):
        await watch.publish(old, {"type": "end"}, keep=False)
    if data.on and (not was_on or p.watch_code != old):
        await watch.clear(p.watch_code)
    return _out(p)


async def _find(db: AsyncSession, code: str, request: Request) -> Project:
    p = await db.scalar(select(Project).where(Project.watch_code == code)) if watch.PATTERN.match(code) else None
    if p is None or p.is_solo:  # 単体のガチャの隠れたイベント（#346 案 A）は公開しない
        # 総当たりは受け取りの短いリンクと同じ回数制限で止める
        if await short_link_blocked(request):
            raise HTTPException(status_code=status.HTTP_429_TOO_MANY_REQUESTS, detail="リクエスト回数が多すぎます。しばらく待ってから再度お試しください。", headers={"Retry-After": "900"})
        await record_short_link_failure(request)
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="終わりました")
    return p


@router.get("/public/watch/{code}")
async def watch_info(code: str, request: Request, db: AsyncSession = Depends(get_db)):
    return {"on": bool((await _find(db, code, request)).watch_on)}


@router.get("/public/watch/{code}/events")
async def watch_events(code: str, request: Request, db: AsyncSession = Depends(get_db)):
    """SSE。開いた時に最後の数件、その後は回すたびに 1 件。止めたら end を送って閉じる（繋ぎ直しは 404）。"""
    p = await _find(db, code, request)
    if not p.watch_on:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="終わりました")
    await db.close()  # 流している間 DB の接続を持たない
    last = request.headers.get("last-event-id", "")
    after = int(last) if last.isdigit() else 0

    async def gen():
        yield "retry: 3000\n\n"
        async for ev in watch.events(code, after):
            if ev is None:
                yield ": ping\n\n"
                continue
            yield (f"id: {ev['id']}\n" if "id" in ev else "") + f"data: {json.dumps(ev, ensure_ascii=False)}\n\n"
            if ev["type"] == "end":
                return

    return StreamingResponse(gen(), media_type="text/event-stream", headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"})
