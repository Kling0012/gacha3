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


class LocalProjectImportProject(BaseModel):
    name: str = Field(..., min_length=1, max_length=255)
    description: Optional[str] = None
    is_public: bool = True
    allow_search: bool = True

    class Config:
        extra = "forbid"


class LocalProjectImportTag(BaseModel):
    local_id: str = Field(..., min_length=1)
    name: str = Field(..., min_length=1, max_length=100)
    color: Optional[str] = None
    probability: Optional[float] = None
    sort_order: int = 0

    class Config:
        extra = "forbid"


class LocalProjectImportListener(BaseModel):
    local_id: str = Field(..., min_length=1)
    name: str = Field(..., min_length=1, max_length=255)

    class Config:
        extra = "forbid"


class LocalProjectImportPrize(BaseModel):
    local_id: str = Field(..., min_length=1)
    tag_local_id: Optional[str] = None
    name: str = Field(..., min_length=1, max_length=255)
    description: Optional[str] = None
    weight: int = Field(..., gt=0)
    is_lose: bool
    lose_message: Optional[str] = None
    point_value: int = 0

    class Config:
        extra = "forbid"


class LocalProjectImportGacha(BaseModel):
    local_id: str = Field(..., min_length=1)
    name: str = Field(..., min_length=1, max_length=255)
    description: Optional[str] = None
    draw_mode: Literal["exhaustible_set", "exhaustible_target", "repeatable"]
    probability_mode: Literal["weight", "fixed"]
    pity_enabled: bool
    pity_count: Optional[int] = None
    point_ceiling_enabled: bool
    point_ceiling_count: Optional[int] = None
    prizes: List[LocalProjectImportPrize] = Field(..., min_length=1)

    @model_validator(mode="after")
    def validate_conditional_counts(self) -> "LocalProjectImportGacha":
        if self.pity_enabled and (self.pity_count is None or self.pity_count <= 0):
            raise ValueError("pity_count must be positive when pity is enabled")
        if self.point_ceiling_enabled and (
            self.point_ceiling_count is None or self.point_ceiling_count <= 0
        ):
            raise ValueError(
                "point_ceiling_count must be positive when point ceiling is enabled"
            )
        return self

    class Config:
        extra = "forbid"


class LocalProjectImportPayload(BaseModel):
    format: Literal["gacha3-local"]
    version: Literal[1]
    project: LocalProjectImportProject
    tags: List[LocalProjectImportTag]
    listeners: List[LocalProjectImportListener]
    gachas: List[LocalProjectImportGacha]

    @model_validator(mode="after")
    def validate_unique_local_ids(self) -> "LocalProjectImportPayload":
        for field_name, values in (
            ("tags", self.tags),
            ("listeners", self.listeners),
            ("gachas", self.gachas),
        ):
            local_ids = [value.local_id for value in values]
            if len(local_ids) != len(set(local_ids)):
                raise ValueError(f"duplicate {field_name} local_id")

        prize_local_ids = [
            prize.local_id for gacha in self.gachas for prize in gacha.prizes
        ]
        if len(prize_local_ids) != len(set(prize_local_ids)):
            raise ValueError("duplicate prizes local_id")
        return self

    class Config:
        extra = "forbid"
