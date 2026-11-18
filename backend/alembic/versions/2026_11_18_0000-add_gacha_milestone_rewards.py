"""Add gacha milestone reward settings and grants

Revision ID: add_gacha_milestones_001
Revises: add_reset_attempts_001
Create Date: 2026-11-18 00:00:00.000000
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "add_gacha_milestones_001"
down_revision: Union[str, Sequence[str], None] = "add_reset_attempts_001"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column(
        "gacha_sets",
        sa.Column("milestone_enabled", sa.Boolean(), nullable=False, server_default="false"),
    )
    op.add_column("gacha_sets", sa.Column("milestone_count", sa.Integer(), nullable=True))
    op.add_column(
        "gacha_sets",
        sa.Column("milestone_reward_file_id", sa.Integer(), sa.ForeignKey("files.id"), nullable=True),
    )
    op.create_table(
        "gacha_milestone_rewards",
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column("gacha_set_id", sa.Integer(), sa.ForeignKey("gacha_sets.id"), nullable=False, index=True),
        sa.Column("target_id", sa.Integer(), sa.ForeignKey("targets.id"), nullable=False, index=True),
        sa.Column("reward_file_id", sa.Integer(), sa.ForeignKey("files.id"), nullable=False),
        sa.Column("reached_roll_number", sa.Integer(), nullable=False),
        sa.Column("granted_at", sa.DateTime(timezone=True), server_default=sa.func.now()),
        sa.UniqueConstraint(
            "gacha_set_id",
            "target_id",
            name="uix_gacha_milestone_rewards_set_target",
        ),
    )


def downgrade() -> None:
    op.drop_table("gacha_milestone_rewards")
    op.drop_column("gacha_sets", "milestone_reward_file_id")
    op.drop_column("gacha_sets", "milestone_count")
    op.drop_column("gacha_sets", "milestone_enabled")
