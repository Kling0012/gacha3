"""
Project model.
"""
from sqlalchemy import Column, Integer, String, DateTime, Boolean, Text, ForeignKey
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
    is_public = Column(Boolean, default=True, nullable=False)
    password = Column(String(255), nullable=True)  # Optional password protection
    allow_search = Column(Boolean, default=True, nullable=False)  # Show in search results
    created_by = Column(Integer, ForeignKey("users.id"), nullable=False)
    status = Column(
        String(20),
        default=ProjectStatus.ACTIVE.value,
        nullable=False
    )
    created_at = Column(DateTime(timezone=True), server_default=func.now())
    updated_at = Column(DateTime(timezone=True), onupdate=func.now())

    # Relationships
    owner = relationship("User", back_populates="owned_projects", lazy="selectin")
    files = relationship("File", back_populates="project", lazy="selectin")
    gacha_sets = relationship("GachaSet", back_populates="project", lazy="selectin")
    targets = relationship("Target", back_populates="project", lazy="selectin", order_by="Target.created_at")
    distributions = relationship("Distribution", back_populates="project", lazy="selectin")
    prize_tags = relationship("PrizeTag", back_populates="project", lazy="selectin", order_by="PrizeTag.sort_order")

    def __repr__(self):
        return f"<Project(id={self.id}, name={self.name})>"
