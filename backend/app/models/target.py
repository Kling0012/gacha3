"""
Target model for gacha recipients (viewers).
"""
from sqlalchemy import BigInteger, Column, Integer, String, DateTime, Boolean, ForeignKey, Text, JSON
from sqlalchemy.orm import relationship
from sqlalchemy.sql import func
from app.database import Base
import secrets

from app.utils.short_code import new_short_code


class Target(Base):
    """Target (viewer) model for gacha recipients managed by User (streamer)."""

    __tablename__ = "targets"

    id = Column(Integer, primary_key=True, index=True)
    project_id = Column(Integer, ForeignKey("projects.id"), nullable=False, index=True)
    name = Column(String(255), nullable=False)
    dl_token = Column(String(64), unique=True, index=True, nullable=False)  # Permanent download token
    # 人に渡すときの短い別名（/s/{code}）。dl_token と一緒に変わる
    short_code = Column(String(16), unique=True, index=True, nullable=False, default=new_short_code)
    is_archived = Column(Boolean, default=False, nullable=False)
    archived_at = Column(DateTime(timezone=True), nullable=True)
    archived_name = Column(String(255), nullable=True)  # Original name when archived (with date suffix)
    receive_last_opened_at = Column(DateTime(timezone=True), nullable=True)
    # 「人」（D1）。Discord の送り先・名前の重複の判定は人の側（listeners）
    listener_id = Column(Integer, ForeignKey("listeners.id"), nullable=True, index=True)
    common_files = Column(JSON, nullable=True, default=list)  # List of file IDs added as "common files" (not from gacha)
    # ゲストのリンクの期限と預かった量（#389）。ログインした人のリンクは NULL・0（期限なし・数えない）。後始末で量は 0 に戻す
    expires_at = Column(DateTime(timezone=True), nullable=True, index=True)
    guest_bytes = Column(BigInteger, nullable=False, default=0, server_default="0")
    created_at = Column(DateTime(timezone=True), server_default=func.now())
    updated_at = Column(DateTime(timezone=True), onupdate=func.now())

    # Relationships
    project = relationship("Project", back_populates="targets", lazy="raise")
    gacha_rolls = relationship("GachaRoll", back_populates="target", lazy="raise")
    distributions = relationship("Distribution", back_populates="target", lazy="raise")
    listener = relationship("Listener", back_populates="targets", lazy="raise")

    @staticmethod
    def generate_dl_token() -> str:
        """Generate a secure download token."""
        return secrets.token_urlsafe(48)

    def rotate_dl_token(self) -> str:
        """Rotate the download token."""
        self.dl_token = self.generate_dl_token()
        self.short_code = new_short_code()
        return self.dl_token

    def __repr__(self):
        return f"<Target(id={self.id}, name={self.name}, project_id={self.project_id})>"
