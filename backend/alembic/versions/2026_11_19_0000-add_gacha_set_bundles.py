"""Add bundles to gacha sets

Revision ID: add_gacha_set_bundles_001
Revises: add_receive_last_opened_at_001
Create Date: 2026-11-19 00:00:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "add_gacha_set_bundles_001"
down_revision: Union[str, Sequence[str], None] = "add_receive_last_opened_at_001"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column(
        "gacha_sets",
        sa.Column("bundles", sa.JSON(), nullable=False, server_default="[]"),
    )


def downgrade() -> None:
    op.drop_column("gacha_sets", "bundles")
