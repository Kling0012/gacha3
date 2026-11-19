"""Router for the logged-in user's distributed links."""

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.database import get_db
from app.models.user import User
from app.routers.auth import get_current_user
from app.schemas.distribution import MyLinkListResponse
from app.services.distribution import delete_my_link, list_my_links


router = APIRouter()


@router.get("", response_model=MyLinkListResponse)
async def get_my_links(
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """List download links for projects owned by the logged-in user."""
    items = await list_my_links(db, current_user.id)

    return MyLinkListResponse(items=items, total=len(items))


async def delete_my_link_route(
    distribution_id: int,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """Delete a download link for projects owned by the logged-in user."""
    deleted = await delete_my_link(db, distribution_id, current_user.id)
    if not deleted:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND)
