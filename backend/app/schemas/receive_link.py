"""Pydantic schemas for viewer receive links."""

from typing import List, Literal, Optional

from pydantic import BaseModel


class ReceiveLinkCreate(BaseModel):
    """Request body for registering a receive link."""

    link: str


class ReceiveLinkResponse(BaseModel):
    """Response body for a registered receive link."""

    id: int
    target_id: int
    project_name: str
    streamer_name: str
    target_name: str


class ReceiveLinkListItem(BaseModel):
    """A receive link listed for the logged-in viewer."""

    id: int
    project_name: str
    streamer_name: Optional[str]
    target_name: str
    file_count: Optional[int]
    dl_url: Optional[str]
    status: Literal["ok", "rotated", "archived"]

