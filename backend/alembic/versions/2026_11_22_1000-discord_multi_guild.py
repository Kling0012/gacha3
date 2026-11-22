"""Discord のサーバーを複数つなげるようにする（2026-11-22 利用者「複数」）。

足すだけ: discord_guilds の表、listeners.discord_guild_id、users.discord_send_link（既定 true＝今まで通りリンクを付ける）。
今つないでいるサーバー（users.discord_guild_id）は 1 行に写し、その配信者の送り先のある人にサーバーを入れる。
users の前の列は消さない。down は表と列を消す（前の列は残っているので前の動きに戻る）。

Revision ID: discord_multi_guild_001
Revises: add_site_secrets_001
Create Date: 2026-11-22 10:00:00
"""
import sqlalchemy as sa
from alembic import op

revision = "discord_multi_guild_001"
down_revision = "add_site_secrets_001"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "discord_guilds",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("owner_id", sa.Integer(), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        sa.Column("guild_id", sa.String(32), nullable=False),
        sa.Column("name", sa.String(100), nullable=True),
        sa.Column("category_ids", sa.JSON(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.UniqueConstraint("owner_id", "guild_id", name="uq_discord_guilds_owner_guild"),
    )
    op.create_index("ix_discord_guilds_owner_id", "discord_guilds", ["owner_id"])
    op.add_column("listeners", sa.Column("discord_guild_id", sa.String(32), nullable=True))
    op.add_column("users", sa.Column("discord_send_link", sa.Boolean(), nullable=False, server_default=sa.true()))
    op.execute(
        "INSERT INTO discord_guilds (owner_id, guild_id, name, category_ids) "
        "SELECT id, discord_guild_id, discord_guild_name, discord_category_ids FROM users WHERE discord_guild_id IS NOT NULL"
    )
    op.execute(
        "UPDATE listeners SET discord_guild_id = (SELECT u.discord_guild_id FROM users u WHERE u.id = listeners.owner_id) "
        "WHERE discord_channel_id IS NOT NULL"
    )


def downgrade() -> None:
    op.drop_column("users", "discord_send_link")
    op.drop_column("listeners", "discord_guild_id")
    op.drop_index("ix_discord_guilds_owner_id", table_name="discord_guilds")
    op.drop_table("discord_guilds")
