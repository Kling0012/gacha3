"""
PrizeTag model for categorizing gacha prizes.
"""
from sqlalchemy import Column, Integer, String, DateTime, ForeignKey, Index, Numeric, text
from sqlalchemy.orm import relationship
from sqlalchemy.sql import func
from app.database import Base


class PrizeTag(Base):
    """Tag for categorizing gacha prizes (e.g. N, R, SR, SSR, UR, LR).

    レアリティはガチャごとの持ち物（2026-11-27）。gacha_set_id が入っている物はそのガチャだけのレアリティ。
    gacha_set_id が空の物は、ガチャごとに分ける前のプロジェクト単位の残り（ガチャの無いプロジェクトで、
    次に作るガチャの雛形になる）。古い記録が指す行は消さない。
    """

    __tablename__ = "prize_tags"

    id = Column(Integer, primary_key=True, index=True)
    project_id = Column(Integer, ForeignKey("projects.id"), nullable=False, index=True)
    gacha_set_id = Column(Integer, ForeignKey("gacha_sets.id"), nullable=True, index=True)
    name = Column(String(100), nullable=False)
    color = Column(String(7), nullable=True)  # hex color e.g. #FF0000
    probability = Column(Numeric(5, 2), nullable=True)  # タグ確率（固定確率モード用）例: 1.00 = 1%
    sort_order = Column(Integer, nullable=False, default=0)
    created_at = Column(DateTime(timezone=True), server_default=func.now())

    # Relationships
    project = relationship("Project", back_populates="prize_tags", lazy="raise")
    prizes = relationship("GachaPrize", back_populates="tag", lazy="raise")

    __table_args__ = (
        # 名前はガチャの中で 1 つ。プロジェクト単位の残りはプロジェクトの中で 1 つ
        Index("uix_prize_tags_set_name", "gacha_set_id", "name", unique=True,
              postgresql_where=text("gacha_set_id IS NOT NULL"), sqlite_where=text("gacha_set_id IS NOT NULL")),
        Index("uix_prize_tags_project_name_legacy", "project_id", "name", unique=True,
              postgresql_where=text("gacha_set_id IS NULL"), sqlite_where=text("gacha_set_id IS NULL")),
    )

    def __repr__(self):
        return f"<PrizeTag(id={self.id}, name={self.name}, project_id={self.project_id})>"
