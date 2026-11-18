"""add point ceiling system

Revision ID: add_point_ceiling_001
Revises: add_reset_attempts_001
Create Date: 2026-11-18 00:00:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = "add_point_ceiling_001"
down_revision: Union[str, None] = "add_reset_attempts_001"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column(
        "gacha_sets",
        sa.Column("point_ceiling_enabled", sa.Boolean(), nullable=False, server_default="false"),
    )
    op.add_column(
        "gacha_sets",
        sa.Column("point_ceiling_count", sa.Integer(), nullable=True),
    )
    op.add_column(
        "gacha_prizes",
        sa.Column("point_value", sa.Integer(), nullable=False, server_default="0"),
    )
    op.add_column(
        "gacha_rolls",
        sa.Column("is_free_draw", sa.Boolean(), nullable=False, server_default="false"),
    )


def downgrade() -> None:
    op.drop_column("gacha_rolls", "is_free_draw")
    op.drop_column("gacha_prizes", "point_value")
    op.drop_column("gacha_sets", "point_ceiling_count")
    op.drop_column("gacha_sets", "point_ceiling_enabled")
