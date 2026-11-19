"""add gacha pity rules

Revision ID: add_gacha_pity_rules_001
Revises: add_deferred_pity_grants_001
Create Date: 2026-11-19 05:00:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = "add_gacha_pity_rules_001"
down_revision: Union[str, Sequence[str], None] = "add_deferred_pity_grants_001"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column(
        "gacha_sets",
        sa.Column("pity_rules", sa.JSON(), nullable=True),
    )


def downgrade() -> None:
    op.drop_column("gacha_sets", "pity_rules")
