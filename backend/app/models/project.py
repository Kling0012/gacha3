"""
Project model.
"""
from sqlalchemy import Column, Integer, String, DateTime, Boolean, Text, ForeignKey, JSON, false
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
    created_by = Column(Integer, ForeignKey("users.id"), nullable=False, index=True)
    # 自分の一覧で先に出す（#352）。持ち主は 1 人なのでイベントに持つ
    pinned = Column(Boolean, default=False, nullable=False, server_default=false())
    # 持ち主がダッシュボード・ガチャ・抽選の API を使った時刻（#352、1 分以内は書かない）。NULL = まだ
    last_used_at = Column(DateTime(timezone=True), nullable=True)
    # 端末（ログイン無しのガチャ）から受け取りリンクを出すときの、その端末用のイベントの目印（#107）
    local_key = Column(String(64), nullable=True, index=True)
    # 結果を流す Discord のチャンネル（2026-11-22 A-2）。既定はなし。最後の失敗は設定の 1 行に出す
    discord_feed_channel_id = Column(String(32), nullable=True)
    # 個人チャンネルとフィードに共通する本文の 1 行目。NULL = 既定の文面
    discord_message_template = Column(Text, nullable=True)
    theme_id = Column(Integer, nullable=True)  # 受け取りページのデザイン。NULL = 配信者の既定
    discord_feed_guild_id = Column(String(32), nullable=True)
    discord_feed_last_error = Column(String(200), nullable=True)
    # 引いた結果をメンバーの個人チャンネルへ送るサーバー（2026-11-23 案 A）。null = 送らない
    discord_send_guild_id = Column(String(32), nullable=True)
    # ウォッチパーティー（2026-11-22 C-9）。watch_on が偽なら流さない。code は止めても残し、次に始めた時に使い回す
    watch_code = Column(String(32), unique=True, index=True, nullable=True)
    watch_on = Column(Boolean, default=False, nullable=False, server_default=false())
    # 単体のガチャの置き場（#346 案 A）: ガチャちょうど 1 個の隠れたイベント。自分の一覧・公開系には出さない
    is_solo = Column(Boolean, default=False, nullable=False, server_default=false())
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
