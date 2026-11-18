"""Router for the logged-in user's distributed links."""

from fastapi import APIRouter, Depends
from sqlalchemy.ext.asyncio import AsyncSession

from app.database import get_db
from app.models.user import User
from app.routers.auth import get_current_user
from app.schemas.distribution import MyLinkListResponse
from app.services.distribution import list_my_links


router = APIRouter()


@router.get("", response_model=MyLinkListResponse)
async def get_my_links(
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """List download links for projects owned by the logged-in user."""
    items = await list_my_links(db, current_user.id)

    return MyLinkListResponse(items=items, total=len(items))
