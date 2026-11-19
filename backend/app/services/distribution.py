"""Distribution service for owner-scoped link listings."""

from urllib.parse import urlparse

from fastapi import HTTPException, status
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.distribution import Distribution
from app.models.project import Project
from app.models.target import Target
from app.models.user_receive_link import UserReceiveLink
from app.models.user import User
from app.schemas.distribution import MyLinkResponse


def extract_receive_token(receive_link: str) -> str:
    """Extract a receive token from either a public URL or a raw token."""
    path = urlparse(receive_link.strip()).path
    return path.rstrip("/").rsplit("/", 1)[-1]


async def claim_user_receive_link(
    db: AsyncSession,
    user_id: int,
    receive_link: str,
) -> UserReceiveLink:
    """Associate a receive link with the specified account."""
    token = extract_receive_token(receive_link)

    result = await db.execute(select(Target).where(Target.dl_token == token))
    target = result.scalar_one_or_none()
    if target is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="受け取りリンクが見つかりません",
        )

    existing = await db.execute(
        select(UserReceiveLink).where(UserReceiveLink.target_id == target.id)
    )
    if existing.scalar_one_or_none() is not None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="この受け取りリンクは既に登録されています",
        )

    association = UserReceiveLink(user_id=user_id, target_id=target.id)
    db.add(association)
    try:
        await db.commit()
    except IntegrityError:
        await db.rollback()
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="この受け取りリンクは既に登録されています",
        )

    await db.refresh(association)
    return association


async def list_my_links(db: AsyncSession, user_id: int) -> list[MyLinkResponse]:
    """List distributions for projects owned by the specified user."""
    result = await db.execute(
        select(
            Distribution.id,
            Project.name.label("project_name"),
            User.username.label("streamer_name"),
            Target.name.label("target_name"),
            Distribution.file_ids,
            Distribution.download_token,
            Target.dl_token,
            Target.is_archived,
        )
        .join(Target, Distribution.target_id == Target.id)
        .join(Project, Distribution.project_id == Project.id)
        .join(User, Project.created_by == User.id)
        .where(Project.created_by == user_id)
        .order_by(Distribution.created_at.desc(), Distribution.id.desc())
    )

    items = []
    for row in result.all():
        is_valid = (
            not row.is_archived
            and row.download_token is not None
            and row.download_token == row.dl_token
        )
        if row.is_archived:
            link_status = "archived"
        elif not is_valid:
            link_status = "rotated"
        else:
            link_status = "valid"

        items.append(
            MyLinkResponse(
                id=row.id,
                project_name=row.project_name,
                streamer_name=row.streamer_name,
                target_name=row.target_name,
                file_count=len(row.file_ids) if is_valid else None,
                url=f"/dl/{row.dl_token}" if is_valid else None,
                status=link_status,
            )
        )

    return items
