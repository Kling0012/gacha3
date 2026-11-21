"""
Project model.
"""
from sqlalchemy import Column, Integer, String, DateTime, Boolean, Text, ForeignKey, JSON
from sqlalchemy.orm import relationship
from sqlalchemy.sql import func
from app.database import Base
import enum


class ProjectStatus(str, enum.Enum):
    """Project status."""
    ACTIVE = "active"
    ARCHIVED = "archived"


class Project(Base):
    """Project model for multi-tenant organization."""

    __tablename__ = "projects"

    id = Column(Integer, primary_key=True, index=True)
    name = Column(String(255), nullable=False)
    description = Column(Text, nullable=True)
    is_public = Column(Boolean, default=False, nullable=False)  # 既定は出さない（利用者 2026-11-21）。既存の行は変えない
    password = Column(String(255), nullable=True)  # Optional password protection
    allow_search = Column(Boolean, default=False, nullable=False)  # 公開一覧に出す。既定は出さない
    created_by = Column(Integer, ForeignKey("users.id"), nullable=False)
    # 端末（ログイン無しのガチャ）から受け取りリンクを出すときの、その端末用のプロジェクトの目印（#107）
    local_key = Column(String(64), nullable=True, index=True)
    # Bot を招待した Discord のサーバー（#113）
    discord_guild_id = Column(String(32), nullable=True)
    discord_guild_name = Column(String(100), nullable=True)
    # リスナーを作るとき「新しく作る」個人チャンネルのカテゴリ（配信者が Discord で作った物から選ぶ。満杯は飛ばして順に使う、#116）
    discord_category_ids = Column(JSON, nullable=True)
    status = Column(
        String(20),
        default=ProjectStatus.ACTIVE.value,
        nullable=False
    )
    created_at = Column(DateTime(timezone=True), server_default=func.now())
    updated_at = Column(DateTime(timezone=True), onupdate=func.now())

    # Relationships
    owner = relationship("User", back_populates="owned_projects", lazy="raise")
    files = relationship("File", back_populates="project", lazy="raise")
    gacha_sets = relationship("GachaSet", back_populates="project", lazy="raise")
    targets = relationship("Target", back_populates="project", lazy="raise", order_by="Target.created_at")
    distributions = relationship("Distribution", back_populates="project", lazy="raise")
    prize_tags = relationship("PrizeTag", back_populates="project", lazy="raise", order_by="PrizeTag.sort_order")

    def __repr__(self):
        return f"<Project(id={self.id}, name={self.name})>"
