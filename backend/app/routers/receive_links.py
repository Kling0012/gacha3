"""Router for receive links owned by the logged-in user."""

from fastapi import APIRouter, Depends, HTTPException, Request, Response, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.database import get_db
from app.models.user import User
from app.routers.auth import get_current_user
from app.schemas.receive_link import ReceiveLinkCreate, ReceiveLinkListItem, ReceiveLinkResponse
from app.services.receive_link import claim_receive_link, delete_receive_link, list_receive_links


router = APIRouter()


@router.post("", response_model=ReceiveLinkResponse)
async def create_receive_link(
    payload: ReceiveLinkCreate,
    response: Response,
    request: Request,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> ReceiveLinkResponse:
    """Register a receive link for the logged-in user."""
    receive_link, created = await claim_receive_link(
        db,
        current_user.id,
        payload.link,
        request,
    )
    if receive_link is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="この受け取りリンクは追加できません。リンクを確かめてください")

    response.status_code = (
        status.HTTP_201_CREATED if created else status.HTTP_200_OK
    )
    return receive_link


@router.get("", response_model=list[ReceiveLinkListItem])
async def get_receive_links(
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """List receive links the logged-in viewer has added (newest first)."""
    return await list_receive_links(db, current_user.id)


@router.delete("/{link_id}", status_code=status.HTTP_204_NO_CONTENT)
async def remove_receive_link(
    link_id: int,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """Remove one of the logged-in viewer's own receive links."""
    if not await delete_receive_link(db, current_user.id, link_id):
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND)
    return Response(status_code=status.HTTP_204_NO_CONTENT)
