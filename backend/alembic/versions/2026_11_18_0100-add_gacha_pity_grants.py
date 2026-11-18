"""add deferred gacha pity grants

Revision ID: add_gacha_pity_grants_001
Revises: add_point_ceiling_001
Create Date: 2026-11-18 01:00:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = "add_gacha_pity_grants_001"
down_revision: Union[str, None] = "add_point_ceiling_001"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "gacha_pity_grants",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("gacha_set_id", sa.Integer(), nullable=False),
        sa.Column("target_id", sa.Integer(), nullable=False),
        sa.Column("status", sa.String(length=20), nullable=False, server_default="pending"),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("granted_at", sa.DateTime(timezone=True), nullable=True),
        sa.ForeignKeyConstraint(["gacha_set_id"], ["gacha_sets.id"]),
        sa.ForeignKeyConstraint(["target_id"], ["targets.id"]),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_gacha_pity_grants_gacha_set_id", "gacha_pity_grants", ["gacha_set_id"])
    op.create_index("ix_gacha_pity_grants_target_id", "gacha_pity_grants", ["target_id"])
    op.create_index("ix_gacha_pity_grants_status", "gacha_pity_grants", ["status"])


def downgrade() -> None:
    op.drop_index("ix_gacha_pity_grants_status", table_name="gacha_pity_grants")
    op.drop_index("ix_gacha_pity_grants_target_id", table_name="gacha_pity_grants")
    op.drop_index("ix_gacha_pity_grants_gacha_set_id", table_name="gacha_pity_grants")
    op.drop_table("gacha_pity_grants")
