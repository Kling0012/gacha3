"""add local gacha import structures

Revision ID: add_local_gacha_import_001
Revises: add_reset_attempts_001
Create Date: 2026-11-18 00:00:00.000000
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "add_local_gacha_import_001"
down_revision: Union[str, Sequence[str], None] = "add_reset_attempts_001"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column("gacha_sets", sa.Column("point_settings", sa.JSON(), nullable=True))
    op.create_table(
        "gacha_listeners",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("gacha_set_id", sa.Integer(), nullable=False),
        sa.Column("prize_id", sa.Integer(), nullable=False),
        sa.Column("event", sa.String(length=100), nullable=False),
        sa.Column("action", sa.JSON(), nullable=False),
        sa.ForeignKeyConstraint(["gacha_set_id"], ["gacha_sets.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["prize_id"], ["gacha_prizes.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(op.f("ix_gacha_listeners_id"), "gacha_listeners", ["id"], unique=False)
    op.create_index(
        op.f("ix_gacha_listeners_gacha_set_id"),
        "gacha_listeners",
        ["gacha_set_id"],
        unique=False,
    )
    op.create_index(
        op.f("ix_gacha_listeners_prize_id"),
        "gacha_listeners",
        ["prize_id"],
        unique=False,
    )


def downgrade() -> None:
    op.drop_index(op.f("ix_gacha_listeners_prize_id"), table_name="gacha_listeners")
    op.drop_index(op.f("ix_gacha_listeners_gacha_set_id"), table_name="gacha_listeners")
    op.drop_index(op.f("ix_gacha_listeners_id"), table_name="gacha_listeners")
    op.drop_table("gacha_listeners")
    op.drop_column("gacha_sets", "point_settings")
