"""Router for viewer receive link registration."""

from fastapi import APIRouter, Depends, Response
from sqlalchemy.ext.asyncio import AsyncSession

from app.database import get_db
from app.models.user import User
from app.routers.auth import get_current_user
from app.schemas.target import ReceiveLinkRegisterRequest
from app.services.target import register_viewer_receive_link


router = APIRouter()


@router.post("")
async def register_receive_link(
    request: ReceiveLinkRegisterRequest,
    response: Response,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """Register a receive link for the logged-in viewer."""
    created = await register_viewer_receive_link(db, current_user.id, request.receive_link)
    response.status_code = 200 if not created else 201
    return {"created": created}
