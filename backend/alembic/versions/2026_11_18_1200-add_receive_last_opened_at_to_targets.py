"""add receive_last_opened_at to targets

Revision ID: add_receive_last_opened_001
Revises: add_reset_attempts_001
Create Date: 2026-11-18 12:00:00
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = "add_receive_last_opened_001"
down_revision: Union[str, Sequence[str], None] = "add_reset_attempts_001"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column(
        "targets",
        sa.Column(
            "receive_last_opened_at",
            sa.DateTime(timezone=True),
            nullable=True,
            server_default=sa.text("NULL"),
        ),
    )


def downgrade() -> None:
    op.drop_column("targets", "receive_last_opened_at")
