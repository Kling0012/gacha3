"""Router for receive links owned by the logged-in user."""

from typing import List

from fastapi import APIRouter, Depends, HTTPException, Response, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.database import get_db
from app.models.user import User
from app.routers.auth import get_current_user
from app.schemas.receive_link import (
    ReceiveLinkCreate,
    ReceiveLinkListItem,
    ReceiveLinkResponse,
)
from app.services.receive_link import claim_receive_link, list_viewer_receive_links


router = APIRouter()


@router.get("", response_model=List[ReceiveLinkListItem])
async def get_receive_links(
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """List receive links saved by the logged-in user."""
    return await list_viewer_receive_links(db, current_user.id)


@router.post("", response_model=ReceiveLinkResponse)
async def create_receive_link(
    payload: ReceiveLinkCreate,
    response: Response,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> ReceiveLinkResponse:
    """Register a receive link for the logged-in user."""
    receive_link, created = await claim_receive_link(
        db,
        current_user.id,
        payload.link,
    )
    if receive_link is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND)

    response.status_code = (
        status.HTTP_201_CREATED if created else status.HTTP_200_OK
    )
    return receive_link
