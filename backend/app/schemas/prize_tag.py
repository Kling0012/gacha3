"""
PrizeTag-related Pydantic schemas.
"""
from datetime import datetime
from typing import Optional, List
from pydantic import BaseModel, Field


# ============== Prize Tag Schemas ==============

class PrizeTagBase(BaseModel):
    """Base prize tag schema."""
    name: str = Field(..., min_length=1, max_length=100)
    color: Optional[str] = Field(None, pattern="^#[0-9A-Fa-f]{6}$", description="Hex color e.g. #FF0000")
    probability: Optional[float] = Field(None, ge=0, le=100, description="タグ確率（％） - 固定確率モード用")
    sort_order: int = Field(default=0, ge=0)


class PrizeTagCreate(PrizeTagBase):
    """Schema for creating a prize tag."""
    pass


class PrizeTagUpdate(BaseModel):
    """Schema for updating a prize tag."""
    name: Optional[str] = Field(None, min_length=1, max_length=100)
    color: Optional[str] = Field(None, pattern="^#[0-9A-Fa-f]{6}$")
    probability: Optional[float] = Field(None, ge=0, le=100, description="タグ確率（％）")
    sort_order: Optional[int] = Field(None, ge=0)


class PrizeTagResponse(PrizeTagBase):
    """Schema for prize tag response."""
    id: int
    project_id: int
    gacha_set_id: Optional[int] = None
    created_at: datetime

    class Config:
        from_attributes = True


class PrizeTagListResponse(BaseModel):
    """Prize tag list response."""
    items: List[PrizeTagResponse]
    total: int
