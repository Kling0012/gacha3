"""Add distribution bonus uses

Revision ID: add_distribution_bonus_uses_001
Revises: add_gacha_draws_001
Create Date: 2026-11-19 00:00:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "add_distribution_bonus_uses_001"
down_revision: Union[str, Sequence[str], None] = "add_gacha_draws_001"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "distribution_bonus_uses",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("gacha_set_id", sa.Integer(), nullable=False),
        sa.Column("target_id", sa.Integer(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.ForeignKeyConstraint(["gacha_set_id"], ["gacha_sets.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["target_id"], ["targets.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("gacha_set_id", "target_id", name="uq_distribution_bonus_uses_gacha_target"),
    )
    op.create_index(op.f("ix_distribution_bonus_uses_id"), "distribution_bonus_uses", ["id"], unique=False)
    op.create_index(
        op.f("ix_distribution_bonus_uses_gacha_set_id"),
        "distribution_bonus_uses",
        ["gacha_set_id"],
        unique=False,
    )
    op.create_index(
        op.f("ix_distribution_bonus_uses_target_id"),
        "distribution_bonus_uses",
        ["target_id"],
        unique=False,
    )


def downgrade() -> None:
    op.drop_index(op.f("ix_distribution_bonus_uses_target_id"), table_name="distribution_bonus_uses")
    op.drop_index(op.f("ix_distribution_bonus_uses_gacha_set_id"), table_name="distribution_bonus_uses")
    op.drop_index(op.f("ix_distribution_bonus_uses_id"), table_name="distribution_bonus_uses")
    op.drop_table("distribution_bonus_uses")
