"""
Password reset token model.
"""
from sqlalchemy import Column, Integer, String, DateTime, ForeignKey
from sqlalchemy.orm import relationship
from sqlalchemy.sql import func
from app.database import Base
import secrets


class PasswordResetToken(Base):
    """Password reset token for password recovery."""

    __tablename__ = "password_reset_tokens"

    id = Column(Integer, primary_key=True, index=True)
    token = Column(String(64), unique=True, index=True, nullable=False)
    user_id = Column(Integer, ForeignKey("users.id"), nullable=False)
    expires_at = Column(DateTime(timezone=True), nullable=False)
    used_at = Column(DateTime(timezone=True), nullable=True)
    # 6桁コードは総当たり可能な空間のため、コード検証の失敗回数を数えて
    # 上限（MAX_RESET_CODE_ATTEMPTS）到達時にトークンを使えなくする
    failed_attempts = Column(Integer, nullable=False, default=0, server_default="0")
    created_at = Column(DateTime(timezone=True), server_default=func.now())

    # Relationships
    user = relationship("User", foreign_keys=[user_id])

    def __repr__(self):
        return f"<PasswordResetToken(token={self.token[:8]}...)>"

    @staticmethod
    def generate_token() -> str:
        """Generate a secure 6-digit code."""
        return f"{secrets.randbelow(1000000):06d}"

    @property
    def is_used(self) -> bool:
        return self.used_at is not None

    @property
    def is_expired(self) -> bool:
        from datetime import datetime, timezone
        expires_at = self.expires_at
        if expires_at.tzinfo is None:
            # SQLite(aiosqlite) は naive で返るため UTC とみなす
            expires_at = expires_at.replace(tzinfo=timezone.utc)
        return datetime.now(timezone.utc) > expires_at
