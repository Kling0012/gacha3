"""
Project-related Pydantic schemas.
Simplified: Owner-based access control.
"""
from datetime import datetime
from typing import Any, Optional, List
from pydantic import BaseModel, Field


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


# ============== Local Gacha Import Schemas ==============

class LocalGachaImportProject(BaseModel):
    name: str = Field(..., min_length=1, max_length=255)
    description: Optional[str] = None
    is_public: bool = False
    allow_search: bool = False


class LocalGachaImportTag(BaseModel):
    local_id: str = Field(..., min_length=1)
    name: str = Field(..., min_length=1, max_length=100)
    color: Optional[str] = Field(None, pattern=r"^#[0-9A-Fa-f]{6}$")
    probability: Optional[float] = None
    sort_order: int = 0


class LocalGachaImportPrize(BaseModel):
    local_id: str = Field(..., min_length=1)
    tag_local_id: Optional[str] = None
    name: str = Field(..., min_length=1, max_length=255)
    description: Optional[str] = None
    weight: int = Field(..., ge=1)
    is_lose: bool = False
    lose_message: Optional[str] = None


class LocalGachaImportListener(BaseModel):
    local_id: str = Field(..., min_length=1)
    event: str = Field(..., min_length=1, max_length=100)
    prize_local_id: str = Field(..., min_length=1)
    action: dict[str, Any]


class LocalGachaImportSet(BaseModel):
    local_id: str = Field(..., min_length=1)
    name: str = Field(..., min_length=1, max_length=255)
    description: Optional[str] = None
    draw_mode: str = Field(
        default="repeatable",
        pattern="^(exhaustible_set|exhaustible_target|exhaustible|repeatable)$",
    )
    probability_mode: str = Field(default="weight", pattern="^(weight|fixed)$")
    pity: Optional[dict[str, Any]] = None
    point_settings: Optional[dict[str, Any]] = None
    prizes: list[LocalGachaImportPrize] = []
    listeners: list[LocalGachaImportListener] = []


class LocalGachaImportPayload(BaseModel):
    project: LocalGachaImportProject
    tags: list[LocalGachaImportTag] = []
    gacha_sets: list[LocalGachaImportSet] = []
