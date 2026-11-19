"""add gacha draw kind

Revision ID: add_gacha_draw_kind_001
Revises: add_deferred_pity_grants_001
Create Date: 2026-11-19 04:00:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "add_gacha_draw_kind_001"
down_revision: Union[str, None] = "add_deferred_pity_grants_001"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column(
        "gacha_draws",
        sa.Column("kind", sa.String(length=20), nullable=False, server_default="normal"),
    )


def downgrade() -> None:
    op.drop_column("gacha_draws", "kind")
