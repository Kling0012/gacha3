"""Distribution service for owner-scoped link listings."""

from sqlalchemy import delete, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.distribution import Distribution
from app.models.project import Project
from app.models.target import Target
from app.models.user import User
from app.schemas.distribution import MyLinkResponse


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


async def delete_my_link(db: AsyncSession, distribution_id: int, user_id: int) -> bool:
    """Delete a distribution link for a project owned by the specified user."""
    result = await db.execute(
        delete(Distribution)
        .where(
            Distribution.id == distribution_id,
            Distribution.project_id.in_(
                select(Project.id).where(Project.created_by == user_id)
            ),
        )
        .execution_options(synchronize_session=False)
    )
    await db.commit()
    return result.rowcount > 0
