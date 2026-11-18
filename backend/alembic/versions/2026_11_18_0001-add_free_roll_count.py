"""add free roll count to gacha sets

Revision ID: add_free_roll_count_001
Revises: add_point_ceiling_001
Create Date: 2026-11-18 00:01:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "add_free_roll_count_001"
down_revision: Union[str, None] = "add_point_ceiling_001"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column("gacha_sets", sa.Column("free_roll_count", sa.Integer(), nullable=True))


def downgrade() -> None:
    op.drop_column("gacha_sets", "free_roll_count")
