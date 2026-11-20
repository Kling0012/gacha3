"""Add gacha pity grants

Revision ID: add_gacha_pity_grants_001
Revises: ('add_gacha_draw_kind_001', 'add_comp_to_gacha_rolls_001', 'add_gacha_pity_rules_001')
Create Date: 2026-11-20 00:00:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "add_gacha_pity_grants_001"
down_revision: Union[str, Sequence[str], None] = (
    "add_gacha_draw_kind_001",
    "add_comp_to_gacha_rolls_001",
    "add_gacha_pity_rules_001",
)
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "gacha_pity_grants",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("gacha_set_id", sa.Integer(), nullable=False),
        sa.Column("target_id", sa.Integer(), nullable=False),
        sa.Column("gacha_prize_id", sa.Integer(), nullable=False),
        sa.Column("status", sa.String(length=20), server_default="pending", nullable=False),
        sa.Column("granted_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=True),
        sa.ForeignKeyConstraint(["gacha_set_id"], ["gacha_sets.id"]),
        sa.ForeignKeyConstraint(["target_id"], ["targets.id"]),
        sa.ForeignKeyConstraint(["gacha_prize_id"], ["gacha_prizes.id"]),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint(
            "gacha_set_id",
            "target_id",
            "gacha_prize_id",
            name="uq_gacha_pity_grants_target_prize",
        ),
    )
    op.create_index(
        op.f("ix_gacha_pity_grants_gacha_set_id"),
        "gacha_pity_grants",
        ["gacha_set_id"],
    )
    op.create_index(
        op.f("ix_gacha_pity_grants_target_id"),
        "gacha_pity_grants",
        ["target_id"],
    )
    op.create_index(
        op.f("ix_gacha_pity_grants_gacha_prize_id"),
        "gacha_pity_grants",
        ["gacha_prize_id"],
    )


def downgrade() -> None:
    op.drop_index(op.f("ix_gacha_pity_grants_gacha_prize_id"), table_name="gacha_pity_grants")
    op.drop_index(op.f("ix_gacha_pity_grants_target_id"), table_name="gacha_pity_grants")
    op.drop_index(op.f("ix_gacha_pity_grants_gacha_set_id"), table_name="gacha_pity_grants")
    op.drop_table("gacha_pity_grants")
