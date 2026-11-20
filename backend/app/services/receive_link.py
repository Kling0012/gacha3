"""Service for registering viewer receive links."""

from urllib.parse import urlsplit

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.project import Project
from app.models.receive_link import ViewerReceiveLink
from app.models.target import Target
from app.models.user import User
from app.schemas.receive_link import ReceiveLinkResponse
from app.schemas.receive_link import ViewerReceiveLinkResponse
from app.services.target import get_target_dl_page_data


async def claim_receive_link(
    db: AsyncSession,
    user_id: int,
    link: str,
) -> tuple[ReceiveLinkResponse, bool]:
    """Register a receive link idempotently for the given user."""
    token = urlsplit(link.strip()).path.rsplit("/", maxsplit=1)[-1]
    if not token:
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


async def list_viewer_receive_links(
    db: AsyncSession,
    user_id: int,
) -> list[ViewerReceiveLinkResponse]:
    """List receive links saved by the given user, newest first."""
    result = await db.execute(
        select(
            ViewerReceiveLink,
            Target.name,
            Target.dl_token,
            Target.is_archived,
            Project.name,
            User.username,
        )
        .join(Target, ViewerReceiveLink.target_id == Target.id)
        .join(Project, Target.project_id == Project.id)
        .join(User, Project.created_by == User.id)
        .where(ViewerReceiveLink.user_id == user_id)
        .order_by(
            ViewerReceiveLink.added_at.desc(),
            ViewerReceiveLink.id.desc(),
        )
    )
    rows = result.all()

    responses = []
    for receive_link, target_name, dl_token, is_archived, project_name, streamer_name in rows:
        if is_archived:
            link_status = "archived"
        elif receive_link.dl_token != dl_token:
            link_status = "rotated"
        else:
            link_status = "ok"

        file_count = None
        dl_url = None
        if link_status == "ok":
            dl_page = await get_target_dl_page_data(db, dl_token)
            file_count = dl_page["total_files"]
            dl_url = f"/dl/{dl_token}"

        responses.append(
            ViewerReceiveLinkResponse(
                id=receive_link.id,
                project_name=project_name,
                streamer_name=streamer_name,
                target_name=target_name,
                file_count=file_count,
                dl_url=dl_url,
                status=link_status,
            )
        )
    return responses
