"""Discord Bot（#113〜#116）: projects.discord_guild_*・discord_category_ids、targets.discord_channel_id ほか

列を足すだけ。既存の行は null（Bot では送らない）。

Revision ID: add_discord_bot_001
Revises: add_show_rates_001
Create Date: 2026-11-21 05:00:00
"""
import sqlalchemy as sa
from alembic import op

revision = "add_discord_bot_001"
down_revision = "add_show_rates_001"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("projects", sa.Column("discord_guild_id", sa.String(32), nullable=True))
    op.add_column("projects", sa.Column("discord_guild_name", sa.String(100), nullable=True))
    op.add_column("projects", sa.Column("discord_category_ids", sa.JSON(), nullable=True))
    op.add_column("targets", sa.Column("discord_channel_id", sa.String(32), nullable=True))
    op.add_column("targets", sa.Column("discord_last_sent_at", sa.DateTime(timezone=True), nullable=True))
    op.add_column("targets", sa.Column("discord_last_error", sa.String(200), nullable=True))


def downgrade() -> None:
    op.drop_column("targets", "discord_last_error")
    op.drop_column("targets", "discord_last_sent_at")
    op.drop_column("targets", "discord_channel_id")
    op.drop_column("projects", "discord_category_ids")
    op.drop_column("projects", "discord_guild_name")
    op.drop_column("projects", "discord_guild_id")
