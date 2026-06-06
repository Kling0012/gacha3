"""
Distribution model for prize delivery per user.
"""
from sqlalchemy import Column, Integer, String, DateTime, Boolean, ForeignKey, JSON, Text
from sqlalchemy.orm import relationship
from sqlalchemy.sql import func
from app.database import Base


class Distribution(Base):
    """Distribution record containing download files for a user's prizes."""

    __tablename__ = "distributions"

    id = Column(Integer, primary_key=True, index=True)
    project_id = Column(Integer, ForeignKey("projects.id"), nullable=False, index=True)
    target_id = Column(Integer, ForeignKey("targets.id"), nullable=False, index=True)
    gacha_set_id = Column(Integer, ForeignKey("gacha_sets.id"), nullable=True, index=True)
    download_token = Column(String(64), unique=True, index=True, nullable=True)
    file_ids = Column(JSON, nullable=False, default=list)  # List of file IDs the target won
    is_downloaded = Column(Boolean, default=False, nullable=False)
    downloaded_at = Column(DateTime(timezone=True), nullable=True)
    created_at = Column(DateTime(timezone=True), server_default=func.now())

    # Relationships
    project = relationship("Project", back_populates="distributions", lazy="selectin")
    target = relationship("Target", back_populates="distributions", lazy="selectin")
    gacha_set = relationship("GachaSet", back_populates="distributions", lazy="selectin")

    def add_file(self, file_id: int) -> bool:
        """Add a file to the distribution if not already present."""
        if file_id not in self.file_ids:
            self.file_ids = self.file_ids + [file_id]
            return True
        return False

    def __repr__(self):
        return f"<Distribution(id={self.id}, target_id={self.target_id}, file_count={len(self.file_ids)})>"
