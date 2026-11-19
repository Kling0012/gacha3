"""Add choice-based pity grants

Revision ID: add_choice_pity_grants_001
Revises: add_distribution_bonus_uses_001
Create Date: 2026-11-19 01:00:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "add_choice_pity_grants_001"
down_revision: Union[str, Sequence[str], None] = "add_distribution_bonus_uses_001"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column(
        "gacha_sets",
        sa.Column(
            "pity_grant_type",
            sa.String(length=20),
            nullable=False,
            server_default="all",
        ),
    )
    op.create_table(
        "gacha_pity_grants",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("gacha_set_id", sa.Integer(), nullable=False),
        sa.Column("target_id", sa.Integer(), nullable=False),
        sa.Column("candidate_prize_ids", sa.JSON(), nullable=False),
        sa.Column("selected_prize_id", sa.Integer(), nullable=True),
        sa.Column("status", sa.String(length=20), nullable=False, server_default="pending"),
        sa.Column("chosen_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.ForeignKeyConstraint(["gacha_set_id"], ["gacha_sets.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["target_id"], ["targets.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["selected_prize_id"], ["gacha_prizes.id"]),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(op.f("ix_gacha_pity_grants_id"), "gacha_pity_grants", ["id"], unique=False)
    op.create_index(op.f("ix_gacha_pity_grants_gacha_set_id"), "gacha_pity_grants", ["gacha_set_id"], unique=False)
    op.create_index(op.f("ix_gacha_pity_grants_target_id"), "gacha_pity_grants", ["target_id"], unique=False)
    op.create_index(op.f("ix_gacha_pity_grants_status"), "gacha_pity_grants", ["status"], unique=False)


def downgrade() -> None:
    op.drop_index(op.f("ix_gacha_pity_grants_status"), table_name="gacha_pity_grants")
    op.drop_index(op.f("ix_gacha_pity_grants_target_id"), table_name="gacha_pity_grants")
    op.drop_index(op.f("ix_gacha_pity_grants_gacha_set_id"), table_name="gacha_pity_grants")
    op.drop_index(op.f("ix_gacha_pity_grants_id"), table_name="gacha_pity_grants")
    op.drop_table("gacha_pity_grants")
    op.drop_column("gacha_sets", "pity_grant_type")
