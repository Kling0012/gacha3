"""Distribution-related Pydantic schemas."""

from datetime import datetime
from typing import List, Literal, Optional

from pydantic import BaseModel, ConfigDict, Field


class MyLinkResponse(BaseModel):
    """Response schema for a link distributed by the logged-in user."""

    id: int
    project_name: str
    streamer_name: Optional[str]
    target_name: str
    file_count: Optional[int]
    url: Optional[str]
    status: Literal["valid", "rotated", "archived"]


class MyLinkListResponse(BaseModel):
    """Response schema for the logged-in user's links."""

    items: List[MyLinkResponse]
    total: int


class UserReceiveLinkClaimRequest(BaseModel):
    """Request schema for claiming a receive link by URL or token."""

    receive_link: str = Field(..., min_length=1, max_length=2048)


class UserReceiveLinkResponse(BaseModel):
    """Response schema for a claimed receive link."""

    model_config = ConfigDict(from_attributes=True)

    id: int
    user_id: int
    target_id: int
    created_at: datetime
