"""
Project-related Pydantic schemas.
Simplified: Owner-based access control.
"""
from datetime import datetime
from typing import Optional, List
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
