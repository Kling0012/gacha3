"""Service for registering viewer receive links."""

from urllib.parse import urlsplit

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.project import Project
from app.models.receive_link import ViewerReceiveLink
from app.models.target import Target
from app.models.user import User
from app.schemas.receive_link import ReceiveLinkResponse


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
