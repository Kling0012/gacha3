"""Add bundle price to gacha sets

Revision ID: add_gacha_bundle_price_001
Revises: add_distribution_bonus_uses_001
Create Date: 2026-11-19 03:40:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "add_gacha_bundle_price_001"
down_revision: Union[str, None] = "add_distribution_bonus_uses_001"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column("gacha_sets", sa.Column("bundle_price", sa.Integer(), nullable=True))


def downgrade() -> None:
    op.drop_column("gacha_sets", "bundle_price")
