"""Add gacha pity grants

Revision ID: add_gacha_pity_grants_001
Revises: add_gacha_draws_001, add_gacha_point_settings_001, add_receive_last_opened_at_001
Create Date: 2026-11-19 00:00:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "add_gacha_pity_grants_001"
down_revision: Union[str, Sequence[str], None] = (
    "add_gacha_draws_001",
    "add_gacha_point_settings_001",
    "add_receive_last_opened_at_001",
)
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "gacha_pity_grants",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("gacha_set_id", sa.Integer(), nullable=False),
        sa.Column("target_id", sa.Integer(), nullable=False),
        sa.Column(
            "status",
            sa.String(length=20),
            server_default="pending",
            nullable=False,
        ),
        sa.Column("selected_prize_id", sa.Integer(), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
        sa.Column("selected_at", sa.DateTime(timezone=True), nullable=True),
        sa.ForeignKeyConstraint(["gacha_set_id"], ["gacha_sets.id"]),
        sa.ForeignKeyConstraint(["selected_prize_id"], ["gacha_prizes.id"]),
        sa.ForeignKeyConstraint(["target_id"], ["targets.id"]),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(op.f("ix_gacha_pity_grants_id"), "gacha_pity_grants", ["id"])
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
        op.f("ix_gacha_pity_grants_status"),
        "gacha_pity_grants",
        ["status"],
    )


def downgrade() -> None:
    op.drop_index(op.f("ix_gacha_pity_grants_status"), table_name="gacha_pity_grants")
    op.drop_index(
        op.f("ix_gacha_pity_grants_target_id"), table_name="gacha_pity_grants"
    )
    op.drop_index(
        op.f("ix_gacha_pity_grants_gacha_set_id"), table_name="gacha_pity_grants"
    )
    op.drop_index(op.f("ix_gacha_pity_grants_id"), table_name="gacha_pity_grants")
    op.drop_table("gacha_pity_grants")
