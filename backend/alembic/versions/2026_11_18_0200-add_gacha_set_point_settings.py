"""Add point settings to gacha sets

Revision ID: add_gacha_point_settings_001
Revises: add_gacha_roll_pt_spent_001
Create Date: 2026-11-18 02:00:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = "add_gacha_point_settings_001"
down_revision: Union[str, None] = "add_gacha_roll_pt_spent_001"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column("gacha_sets", sa.Column("pt_per_roll", sa.Integer(), nullable=True))
    op.add_column("gacha_sets", sa.Column("bundle_count", sa.Integer(), nullable=True))
    op.add_column("gacha_sets", sa.Column("completion_pt", sa.Integer(), nullable=True))
    op.add_column(
        "gacha_sets",
        sa.Column("free_roll_count", sa.Integer(), nullable=False, server_default="0"),
    )


def downgrade() -> None:
    op.drop_column("gacha_sets", "free_roll_count")
    op.drop_column("gacha_sets", "completion_pt")
    op.drop_column("gacha_sets", "bundle_count")
    op.drop_column("gacha_sets", "pt_per_roll")
