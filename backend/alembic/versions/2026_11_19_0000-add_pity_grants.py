"""Add deferred pity grants table

Revision ID: add_pity_grants_001
Revises: add_receive_last_opened_at_001
Create Date: 2026-11-19 00:00:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = "add_pity_grants_001"
down_revision: Union[str, Sequence[str], None] = "add_receive_last_opened_at_001"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "pity_grants",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("gacha_set_id", sa.Integer(), nullable=False),
        sa.Column("target_id", sa.Integer(), nullable=False),
        sa.Column("status", sa.String(length=20), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("granted_at", sa.DateTime(timezone=True), nullable=True),
        sa.ForeignKeyConstraint(["gacha_set_id"], ["gacha_sets.id"]),
        sa.ForeignKeyConstraint(["target_id"], ["targets.id"]),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("gacha_set_id", "target_id", name="uq_pity_grants_gacha_set_target"),
    )
    op.create_index(op.f("ix_pity_grants_gacha_set_id"), "pity_grants", ["gacha_set_id"])
    op.create_index(op.f("ix_pity_grants_target_id"), "pity_grants", ["target_id"])


def downgrade() -> None:
    op.drop_index(op.f("ix_pity_grants_target_id"), table_name="pity_grants")
    op.drop_index(op.f("ix_pity_grants_gacha_set_id"), table_name="pity_grants")
    op.drop_table("pity_grants")
