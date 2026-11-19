"""Model for receive links saved by logged-in users."""

from sqlalchemy import Column, DateTime, ForeignKey, Integer, String, UniqueConstraint
from sqlalchemy.orm import relationship
from sqlalchemy.sql import func

from app.database import Base


class ViewerReceiveLink(Base):
    """A receive link saved by a user for a target."""

    __tablename__ = "viewer_receive_links"
    __table_args__ = (
        UniqueConstraint(
            "user_id",
            "target_id",
            name="uq_viewer_receive_links_user_target",
        ),
    )

    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(
        Integer,
        ForeignKey("users.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    target_id = Column(
        Integer,
        ForeignKey("targets.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    dl_token = Column(String(64), nullable=False, index=True)
    added_at = Column(DateTime(timezone=True), nullable=False, server_default=func.now())

    user = relationship("User", lazy="raise")
    target = relationship("Target", lazy="raise")
