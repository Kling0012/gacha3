"""
Project-related Pydantic schemas.
Simplified: Owner-based access control.
"""
from datetime import datetime
from typing import Optional, List, Literal

from pydantic import BaseModel, Field, model_validator


# ============== Project Schemas ==============

class ProjectBase(BaseModel):
    """Base project schema."""
    name: str = Field(..., min_length=1, max_length=255)
    description: Optional[str] = None


class ProjectCreate(ProjectBase):
    """Schema for creating a project."""
    is_public: bool = True
    password: Optional[str] = None
    allow_search: bool = True


class ProjectUpdate(BaseModel):
    """Schema for updating a project."""
    name: Optional[str] = Field(None, min_length=1, max_length=255)
    description: Optional[str] = None
    is_public: Optional[bool] = None
    password: Optional[str] = None
    allow_search: Optional[bool] = None


class ProjectResponse(ProjectBase):
    """Schema for project response."""
    id: int
    is_public: bool
    has_password: bool
    allow_search: bool
    created_by: int
    status: str
    created_at: datetime
    target_count: int = 0  # Active targets
    gacha_set_count: int = 0
    is_owner: bool = False

    class Config:
        from_attributes = True


class ProjectListResponse(BaseModel):
    """Paginated project list response."""
    items: List[ProjectResponse]
    total: int
    page: int
    page_size: int
    pages: int


class LocalImportListener(BaseModel):
    name: str = Field(..., min_length=1, max_length=255)

    class Config:
        extra = "forbid"


class LocalImportPrize(BaseModel):
    name: str = Field(..., min_length=1, max_length=255)
    weight: int = Field(..., gt=0)
    is_lose: bool
    file_id: int = Field(..., gt=0)

    class Config:
        extra = "forbid"


class LocalImportGacha(BaseModel):
    name: str = Field(..., min_length=1, max_length=255)
    draw_mode: Literal["exhaustible", "exhaustible_set", "exhaustible_target", "repeatable"]
    probability_mode: Literal["weight", "fixed"]
    pity_enabled: bool
    pity_count: Optional[int] = None
    prizes: List[LocalImportPrize] = Field(..., min_length=1)

    @model_validator(mode="after")
    def validate_pity_settings(self) -> "LocalImportGacha":
        if self.pity_enabled and (self.pity_count is None or self.pity_count <= 0):
            raise ValueError("pity_count must be positive when pity is enabled")
        return self

    class Config:
        extra = "forbid"


class LocalImportPayload(BaseModel):
    format: Literal["gacha3-local"]
    version: Literal[1]
    listeners: List[LocalImportListener] = Field(..., min_length=1)
    gachas: List[LocalImportGacha] = Field(..., min_length=1)

    class Config:
        extra = "forbid"
