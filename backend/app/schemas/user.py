"""
User-related Pydantic schemas.
"""
from datetime import datetime
from typing import Optional
from pydantic import BaseModel, EmailStr, Field



class UserBase(BaseModel):
    """Base user schema."""
    email: EmailStr
    username: Optional[str] = None


class UserCreate(UserBase):
    """Schema for user registration."""
    password: str = Field(..., min_length=6, max_length=100)


class UserPublicCreate(UserBase):
    """Schema for public user registration."""

    email: EmailStr
    password: str = Field(..., max_length=100)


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
    created_at: datetime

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
