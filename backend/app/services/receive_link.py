"""Service for registering viewer receive links."""

from urllib.parse import urlsplit

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.project import Project
from app.models.receive_link import ViewerReceiveLink
from app.models.target import Target
from app.models.user import User
from app.schemas.receive_link import ReceiveLinkListItem, ReceiveLinkResponse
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
) -> list[ReceiveLinkListItem]:
    """List receive links saved by the specified user, newest first."""
    result = await db.execute(
        select(
            ViewerReceiveLink.id,
            ViewerReceiveLink.dl_token,
            Target.name,
            Target.archived_name,
            Target.dl_token.label("target_dl_token"),
            Target.is_archived,
            Project.name.label("project_name"),
            User.username.label("streamer_name"),
        )
        .join(Target, ViewerReceiveLink.target_id == Target.id)
        .join(Project, Target.project_id == Project.id)
        .join(User, Project.created_by == User.id)
        .where(ViewerReceiveLink.user_id == user_id)
        .order_by(ViewerReceiveLink.added_at.desc(), ViewerReceiveLink.id.desc())
    )

    items = []
    for row in result.all():
        if row.is_archived:
            link_status = "archived"
        elif row.dl_token != row.target_dl_token:
            link_status = "rotated"
        else:
            link_status = "ok"

        display_name = (
            row.archived_name
            if row.is_archived and row.archived_name
            else row.name
        )
        if link_status == "ok":
            page = await get_target_dl_page_data(db, row.dl_token)
            file_count = page["total_files"]
            dl_url = f"/dl/{row.dl_token}"
        else:
            file_count = None
            dl_url = None

        items.append(
            ReceiveLinkListItem(
                id=row.id,
                project_name=row.project_name,
                streamer_name=row.streamer_name,
                target_name=display_name,
                file_count=file_count,
                dl_url=dl_url,
                status=link_status,
            )
        )

    return items
