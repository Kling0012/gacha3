"""
User-related Pydantic schemas.
"""
from datetime import datetime
from typing import Optional
from pydantic import BaseModel, EmailStr, Field, field_validator



class UserBase(BaseModel):
    """Base user schema."""
    email: EmailStr
    username: Optional[str] = None


class UserCreate(UserBase):
    """Schema for user registration."""
    username: Optional[str] = Field(None, max_length=100)  # users.username は 100 文字（#493）
    password: str = Field(..., min_length=6, max_length=100)


class UserLogin(BaseModel):
    """Schema for user login."""
    email: EmailStr
    password: str


class UserResponse(UserBase):
    """Schema for user response."""
    id: int
    site_role: str
    is_active: bool
    storage_quota_bytes: Optional[int] = None
    file_expiry_days: Optional[int] = None
    total_upload_bytes: Optional[int] = None  # 集計値（モデルにはないが管理画面向けに付与）
    quota_bytes: Optional[int] = None  # プランを含めた容量の上限（管理画面向け、NULL は無制限か未集計）
    email_verified_at: Optional[datetime] = None
    last_mode: Optional[str] = None  # streamer | viewer（最後に使った方、NULL は配信者）
    ui_tour: Optional[dict] = None  # 画面の上の案内の進み具合（#350）。NULL は既定値で返す
    created_at: datetime

    @field_validator("ui_tour", mode="before")
    @classmethod
    def _tour_default(cls, v):
        from app.schemas.ui_tour import default_tour
        return default_tour() if v is None else v

    class Config:
        from_attributes = True


class Token(BaseModel):
    """Schema for JWT token response."""
    access_token: str
    token_type: str = "bearer"


class TokenPayload(BaseModel):
    """Schema for JWT token payload."""
    sub: Optional[int] = None  # user_id
    exp: Optional[datetime] = None


class AuthResponse(BaseModel):
    """Schema for authentication response with token and user."""
    access_token: str
    token_type: str = "bearer"
    user: UserResponse
