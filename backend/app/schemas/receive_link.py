"""Pydantic schemas for viewer receive links."""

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
