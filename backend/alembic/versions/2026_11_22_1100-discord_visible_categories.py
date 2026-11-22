"""チャンネルを選ぶときに表示するカテゴリ（2026-11-22 利用者「チャンネルを表示するカテゴリも絞れるように」）。

足すだけ: discord_guilds.visible_category_ids（JSON、null = 全部表示＝今まで通り）。"none" はカテゴリなしのチャンネル。

Revision ID: discord_visible_cats_001
Revises: discord_multi_guild_001
Create Date: 2026-11-22 11:00:00
"""
import sqlalchemy as sa
from alembic import op

revision = "discord_visible_cats_001"
down_revision = "discord_multi_guild_001"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("discord_guilds", sa.Column("visible_category_ids", sa.JSON(), nullable=True))


def downgrade() -> None:
    op.drop_column("discord_guilds", "visible_category_ids")
