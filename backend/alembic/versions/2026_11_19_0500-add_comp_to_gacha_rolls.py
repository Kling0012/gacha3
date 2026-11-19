"""Add comp flag to gacha rolls

Revision ID: add_comp_to_gacha_rolls_001
Revises: add_deferred_pity_grants_001
Create Date: 2026-11-19 05:00:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "add_comp_to_gacha_rolls_001"
down_revision: Union[str, None] = "add_deferred_pity_grants_001"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column(
        "gacha_rolls",
        sa.Column(
            "is_comp",
            sa.Boolean(),
            nullable=False,
            server_default=sa.false(),
        ),
    )


def downgrade() -> None:
    op.drop_column("gacha_rolls", "is_comp")
