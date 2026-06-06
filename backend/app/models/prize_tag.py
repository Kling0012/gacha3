"""
PrizeTag model for categorizing gacha prizes.
"""
from sqlalchemy import Column, Integer, String, DateTime, ForeignKey, UniqueConstraint, Numeric
from sqlalchemy.orm import relationship
from sqlalchemy.sql import func
from app.database import Base


class PrizeTag(Base):
    """Tag for categorizing gacha prizes (e.g. N, R, SR, SSR, UR, LR)."""

    __tablename__ = "prize_tags"

    id = Column(Integer, primary_key=True, index=True)
    project_id = Column(Integer, ForeignKey("projects.id"), nullable=False, index=True)
    name = Column(String(100), nullable=False)
    color = Column(String(7), nullable=True)  # hex color e.g. #FF0000
    probability = Column(Numeric(5, 2), nullable=True)  # タグ確率（固定確率モード用）例: 1.00 = 1%
    sort_order = Column(Integer, nullable=False, default=0)
    created_at = Column(DateTime(timezone=True), server_default=func.now())

    # Relationships
    project = relationship("Project", back_populates="prize_tags", lazy="selectin")
    prizes = relationship("GachaPrize", back_populates="tag", lazy="selectin")

    __table_args__ = (
        UniqueConstraint('project_id', 'name', name='uix_prize_tags_project_name'),
    )

    def __repr__(self):
        return f"<PrizeTag(id={self.id}, name={self.name}, project_id={self.project_id})>"
