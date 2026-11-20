"""Pydantic schemas for viewer receive links."""

from pydantic import BaseModel
from typing import Literal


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


class ViewerReceiveLinkResponse(BaseModel):
    """Response body for a receive link saved by the viewer."""

    id: int
    project_name: str
    streamer_name: str
    target_name: str
    file_count: int | None
    dl_url: str | None
    status: Literal["ok", "rotated", "archived"]
