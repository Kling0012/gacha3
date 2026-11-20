"""Router for receive links owned by the logged-in user."""

from fastapi import APIRouter, Depends, HTTPException, Response, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.database import get_db
from app.models.user import User
from app.routers.auth import get_current_user
from app.schemas.receive_link import ReceiveLinkCreate, ReceiveLinkResponse
from app.services.receive_link import claim_receive_link, delete_receive_link


router = APIRouter()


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


async def delete_receive_link_route(
    receive_link_id: int,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> None:
    """Remove a receive link owned by the logged-in user."""
    deleted = await delete_receive_link(db, receive_link_id, current_user.id)
    if not deleted:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND)
