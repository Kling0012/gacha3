"""Discord の文面（#384）と「新しく取った景品だけ送る」（#385）の列。

足すだけ。既存の行は文面が NULL（今の文面）・新しい分だけは false（全部を送る）。down は列を消すだけ。

Revision ID: s2_discord_msg_001
Revises: s2_prize_override_001
Create Date: 2026-12-08 02:00:00
"""
import sqlalchemy as sa
from alembic import op

revision = "s2_discord_msg_001"
down_revision = "s2_prize_override_001"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("projects", sa.Column("discord_message_template", sa.Text(), nullable=True))
    op.add_column("gacha_sets", sa.Column("discord_new_only", sa.Boolean(), nullable=False, server_default=sa.false()))


def downgrade() -> None:
    op.drop_column("gacha_sets", "discord_new_only")
    op.drop_column("projects", "discord_message_template")
