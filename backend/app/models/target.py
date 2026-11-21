"""
Target model for gacha recipients (viewers).
"""
from sqlalchemy import Column, Integer, String, DateTime, Boolean, ForeignKey, Text, JSON
from sqlalchemy.orm import relationship
from sqlalchemy.sql import func
from app.database import Base
import secrets


class Target(Base):
    """Target (viewer) model for gacha recipients managed by User (streamer)."""

    __tablename__ = "targets"

    id = Column(Integer, primary_key=True, index=True)
    project_id = Column(Integer, ForeignKey("projects.id"), nullable=False, index=True)
    name = Column(String(255), nullable=False)
    dl_token = Column(String(64), unique=True, index=True, nullable=False)  # Permanent download token
    is_archived = Column(Boolean, default=False, nullable=False)
    archived_at = Column(DateTime(timezone=True), nullable=True)
    archived_name = Column(String(255), nullable=True)  # Original name when archived (with date suffix)
    receive_last_opened_at = Column(DateTime(timezone=True), nullable=True)
    # リスナーの Discord 個人チャンネルの Webhook。あれば回すたびに結果を送る（秘密なので API では返さない）
    discord_webhook_url = Column(String(512), nullable=True)
    # Bot の送り先（そのリスナーの個人チャンネル。リスナーを作るときに付ける、#114・#115）
    discord_channel_id = Column(String(32), nullable=True)
    discord_last_sent_at = Column(DateTime(timezone=True), nullable=True)
    discord_last_error = Column(String(200), nullable=True)
    common_files = Column(JSON, nullable=True, default=list)  # List of file IDs added as "common files" (not from gacha)
    created_at = Column(DateTime(timezone=True), server_default=func.now())
    updated_at = Column(DateTime(timezone=True), onupdate=func.now())

    # Relationships
    project = relationship("Project", back_populates="targets", lazy="raise")
    gacha_rolls = relationship("GachaRoll", back_populates="target", lazy="raise")
    distributions = relationship("Distribution", back_populates="target", lazy="raise")

    @staticmethod
    def generate_dl_token() -> str:
        """Generate a secure download token."""
        return secrets.token_urlsafe(48)

    def rotate_dl_token(self) -> str:
        """Rotate the download token."""
        self.dl_token = self.generate_dl_token()
        return self.dl_token

    def __repr__(self):
        return f"<Target(id={self.id}, name={self.name}, project_id={self.project_id})>"
