"""Router for the logged-in user's distributed links."""

from fastapi import APIRouter, Depends, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.database import get_db
from app.models.user import User
from app.routers.auth import get_current_user
from app.schemas.distribution import (
    MyLinkListResponse,
    UserReceiveLinkClaimRequest,
    UserReceiveLinkResponse,
)
from app.services.distribution import claim_user_receive_link, list_my_links


router = APIRouter()


@router.get("", response_model=MyLinkListResponse)
async def get_my_links(
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """List download links for projects owned by the logged-in user."""
    items = await list_my_links(db, current_user.id)

    return MyLinkListResponse(items=items, total=len(items))


@router.post(
    "",
    response_model=UserReceiveLinkResponse,
    status_code=status.HTTP_201_CREATED,
)
async def create_user_receive_link(
    data: UserReceiveLinkClaimRequest,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """Associate a receive link with the logged-in account."""
    return await claim_user_receive_link(db, current_user.id, data.receive_link)
