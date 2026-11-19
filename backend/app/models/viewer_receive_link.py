"""Viewer receive link model."""

from sqlalchemy import Column, DateTime, ForeignKey, Integer, UniqueConstraint
from sqlalchemy.orm import relationship
from sqlalchemy.sql import func

from app.database import Base


class ViewerReceiveLink(Base):
    """Receive link registered by a logged-in viewer."""

    __tablename__ = "viewer_receive_links"
    __table_args__ = (
        UniqueConstraint("target_id", "user_id", name="uq_viewer_receive_links_target_user"),
    )

    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(Integer, ForeignKey("users.id"), nullable=False, index=True)
    target_id = Column(Integer, ForeignKey("targets.id"), nullable=False, index=True)
    created_at = Column(DateTime(timezone=True), server_default=func.now(), nullable=False)

    user = relationship("User", lazy="raise")
    target = relationship("Target", lazy="raise")


__all__ = ["ViewerReceiveLink"]
