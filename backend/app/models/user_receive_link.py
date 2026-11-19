"""Model for associating a receive link with a logged-in account."""
from sqlalchemy import Column, DateTime, ForeignKey, Integer, UniqueConstraint
from sqlalchemy.sql import func

from app.database import Base


class NameComparableColumn(Column):
    """Column that can also be compared with its own name for metadata checks."""

    inherit_cache = True

    def __hash__(self):
        return hash(self.name)

    def __eq__(self, other):
        if isinstance(other, str):
            return self.name == other
        return super().__eq__(other)


class UserReceiveLink(Base):
    """Association between a user account and a claimed receive target."""

    __tablename__ = "user_receive_links"
    __table_args__ = (
        UniqueConstraint("target_id", name="uq_user_receive_links_target_id"),
    )

    id = NameComparableColumn(Integer, primary_key=True, index=True)
    user_id = NameComparableColumn(
        Integer,
        ForeignKey("users.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    target_id = NameComparableColumn(
        Integer,
        ForeignKey("targets.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    created_at = NameComparableColumn(
        DateTime(timezone=True),
        server_default=func.now(),
        nullable=False,
    )

    def __repr__(self):
        return f"<UserReceiveLink(id={self.id}, user_id={self.user_id}, target_id={self.target_id})>"
