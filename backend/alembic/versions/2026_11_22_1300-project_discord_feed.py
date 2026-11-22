"""プロジェクトの結果を流す Discord のチャンネル（2026-11-22 A-2）。

足すだけ: projects.discord_feed_channel_id・discord_feed_guild_id・discord_feed_last_error（全部 null = 流さない＝今まで通り）。

Revision ID: project_discord_feed_001
Revises: discord_visible_cats_001
Create Date: 2026-11-22 13:00:00
"""
import sqlalchemy as sa
from alembic import op

revision = "project_discord_feed_001"
down_revision = "discord_visible_cats_001"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("projects", sa.Column("discord_feed_channel_id", sa.String(32), nullable=True))
    op.add_column("projects", sa.Column("discord_feed_guild_id", sa.String(32), nullable=True))
    op.add_column("projects", sa.Column("discord_feed_last_error", sa.String(200), nullable=True))


def downgrade() -> None:
    op.drop_column("projects", "discord_feed_last_error")
    op.drop_column("projects", "discord_feed_guild_id")
    op.drop_column("projects", "discord_feed_channel_id")
