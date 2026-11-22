"""
User model.
"""
from sqlalchemy import Column, Integer, String, DateTime, Boolean, BigInteger, JSON
from sqlalchemy.orm import relationship
from sqlalchemy.sql import func
from app.database import Base


class User(Base):
    """User model for authentication and authorization (streamers)."""

    __tablename__ = "users"

    id = Column(Integer, primary_key=True, index=True)
    email = Column(String(255), unique=True, index=True, nullable=False)
    password_hash = Column(String(255), nullable=False)
    username = Column(String(100), nullable=True)
    site_role = Column(String(20), default="normal", nullable=False)  # super_admin, normal
    is_active = Column(Boolean, default=True, nullable=False)
    storage_quota_bytes = Column(BigInteger, nullable=True)  # NULL = 無制限
    file_expiry_days = Column(Integer, nullable=True)  # NULL = 無期限

    # Security: Login attempt tracking and lockout
    failed_login_attempts = Column(Integer, default=0, nullable=False)
    locked_until = Column(DateTime(timezone=True), nullable=True)

    # Discord の Bot をつないだサーバーとチャンネルを作るカテゴリ（配信者に 1 つ、D3）
    discord_guild_id = Column(String(32), nullable=True)
    discord_guild_name = Column(String(100), nullable=True)
    discord_category_ids = Column(JSON, nullable=True)
    created_at = Column(DateTime(timezone=True), server_default=func.now())
    updated_at = Column(DateTime(timezone=True), onupdate=func.now())

    # Relationships
    uploaded_files = relationship("File", back_populates="uploader", lazy="raise", foreign_keys="File.uploaded_by")
    owned_projects = relationship("Project", back_populates="owner", lazy="raise")

    def __repr__(self):
        return f"<User(id={self.id}, email={self.email})>"
