"""Distribution-related Pydantic schemas."""

from typing import List, Literal, Optional

from pydantic import BaseModel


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
