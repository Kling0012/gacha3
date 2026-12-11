"""Service for registering viewer receive links."""

import asyncio
from urllib.parse import urlsplit

from fastapi import HTTPException, Request, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.middleware.rate_limit import record_short_link_failure, short_link_blocked
from app.models.project import Project
from app.models.receive_link import ViewerReceiveLink
from app.models.target import Target
from app.models.user import User
from app.schemas.receive_link import ReceiveLinkResponse
from app.utils.short_code import PATTERN


async def claim_receive_link(
    db: AsyncSession,
    user_id: int,
    link: str,
    request: Request,
) -> tuple[ReceiveLinkResponse, bool]:
    """Register a receive link idempotently for the given user."""
    path = urlsplit(link.strip()).path.rstrip("/")
    token = path.rsplit("/", maxsplit=1)[-1]
    if not token:
        return None, False
    if path.endswith(f"/s/{token}"):  # 短いリンク（/s/{code}）も貼れる
        # /s/ の口と同じ守り: 形の合う code だけを引き、外れた失敗は数えて止める
        token = (
            await db.scalar(select(Target.dl_token).where(Target.short_code == token))
            if PATTERN.match(token)
            else None
        )
        if not token:
            if await short_link_blocked(request):
                await asyncio.sleep(1)  # 総当たりを遅らせる
                raise HTTPException(
                    status_code=status.HTTP_429_TOO_MANY_REQUESTS,
                    detail="リクエスト回数が多すぎます。しばらく待ってから再度お試しください。",
                    headers={"Retry-After": "900"},
                )
            await record_short_link_failure(request)
            return None, False

    target_info = await db.execute(
        select(
            Target.id,
            Target.name,
            Project.name,
            User.username,
        )
        .join(Project, Target.project_id == Project.id)
        .join(User, Project.created_by == User.id)
        .where(Target.dl_token == token, Target.is_archived.is_(False))
    )
    row = target_info.first()
    if row is None:
        return None, False

    target_id, target_name, project_name, streamer_name = row
    existing = await db.execute(
        select(ViewerReceiveLink).where(
            ViewerReceiveLink.user_id == user_id,
            ViewerReceiveLink.target_id == target_id,
        )
    )
    receive_link = existing.scalar_one_or_none()
    created = receive_link is None
    if created:
        receive_link = ViewerReceiveLink(
            user_id=user_id,
            target_id=target_id,
            dl_token=token,
        )
        db.add(receive_link)
        await db.commit()
        await db.refresh(receive_link)

    response = ReceiveLinkResponse(
        id=receive_link.id,
        target_id=target_id,
        project_name=project_name,
        streamer_name=streamer_name,
        target_name=target_name,
    )
    return response, created


async def list_receive_links(db: AsyncSession, user_id: int) -> list[dict]:
    """ログインした視聴者が足した受け取りリンクの一覧（新しい順）。"""
    from app.services.target import get_target_dl_page_data

    rows = (await db.execute(
        select(ViewerReceiveLink, Target, Project.name, User.username)
        .join(Target, ViewerReceiveLink.target_id == Target.id)
        .join(Project, Target.project_id == Project.id)
        .join(User, Project.created_by == User.id)
        .where(ViewerReceiveLink.user_id == user_id)
        .order_by(ViewerReceiveLink.added_at.desc(), ViewerReceiveLink.id.desc())
    )).all()
    out = []
    from app.services.guest_links import expired
    for link, target, project_name, streamer_name in rows:
        if target.is_archived or expired(target):  # 期限の切れたゲストのリンク（#389）も止めたリンクとして出す
            status = "archived"
        elif link.dl_token != target.dl_token:
            status = "rotated"
        else:
            status = "ok"
        file_count = None
        if status == "ok":
            page = await get_target_dl_page_data(db, target.dl_token)
            # 受け取りページに出る景品の数（ファイル＋テキスト・リンク、個別に足した物も）
            file_count = len(page["files"]) + len(page["text_entries"]) + len(page.get("pending_entries", [])) + len(page["common_files"]) + len(page["common_text_entries"])
        out.append({
            "id": link.id,
            "project_name": project_name,
            "streamer_name": streamer_name,
            "target_name": target.archived_name or target.name if target.is_archived else target.name,
            "file_count": file_count,
            "dl_url": f"/dl/{target.dl_token}" if status == "ok" else None,
            "status": status,
            "token": link.dl_token,
        })
    return out


async def delete_receive_link(db: AsyncSession, user_id: int, link_id: int) -> bool:
    """自分の行だけを消す。無い・他人の行は False。"""
    link = await db.get(ViewerReceiveLink, link_id)
    if link is None or link.user_id != user_id:
        return False
    await db.delete(link)
    await db.commit()
    return True
