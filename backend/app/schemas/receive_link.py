"""Pydantic schemas for viewer receive links."""

from typing import Optional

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
    """「自分の景品」の 1 行。rotated・archived は dl_url と file_count が null。"""

    id: int
    project_name: str
    streamer_name: Optional[str]
    target_name: str
    file_count: Optional[int]
    dl_url: Optional[str]
    status: str
    token: str  # 本人が登録した時のトークン。端末の記録と重ねないために使う（#388）
