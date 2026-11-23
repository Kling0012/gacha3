"""Discord の送り先をサーバーごとに（2026-11-23 利用者 案 A）。

足すだけ: listener_discord_channels（メンバー × サーバーで 1 つの送り先）、projects.discord_send_guild_id（結果を送るサーバー、null = 送らない）。
今の送り先（listeners.discord_channel_id）は、そのサーバー（無ければ配信者の最初のサーバー）の 1 行に写す。
今まで送っていたプロジェクト（配信者がサーバーをつないでいる物）は、最初のサーバーを選んだ状態にする＝今まで通り届く。
listeners の前の列は消さない。down は表の値を前の列に書き戻してから、表と列を消す。

Revision ID: discord_channel_per_guild_001
Revises: pt_entry_draw_001
Create Date: 2026-11-23 19:40:00
"""
import sqlalchemy as sa
from alembic import op

revision = "discord_channel_per_guild_001"
down_revision = "pt_entry_draw_001"
branch_labels = None
depends_on = None

# 配信者の最初のサーバー（services/discord_guilds.find(None) と同じ: つないだ順の最初、無ければ前の形の列）
FIRST = ("COALESCE((SELECT g.guild_id FROM discord_guilds g WHERE g.owner_id = {owner} ORDER BY g.id LIMIT 1), "
         "(SELECT u.discord_guild_id FROM users u WHERE u.id = {owner}))")


def upgrade() -> None:
    op.create_table(
        "listener_discord_channels",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("listener_id", sa.Integer(), sa.ForeignKey("listeners.id", ondelete="CASCADE"), nullable=False),
        sa.Column("guild_id", sa.String(32), nullable=False),
        sa.Column("channel_id", sa.String(32), nullable=False),
        sa.Column("last_sent_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("last_error", sa.String(200), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.UniqueConstraint("listener_id", "guild_id", name="uq_listener_discord_channels_listener_guild"),
    )
    op.create_index("ix_listener_discord_channels_listener_id", "listener_discord_channels", ["listener_id"])
    op.add_column("projects", sa.Column("discord_send_guild_id", sa.String(32), nullable=True))
    guild = f"COALESCE(l.discord_guild_id, {FIRST.format(owner='l.owner_id')})"
    op.execute(
        "INSERT INTO listener_discord_channels (listener_id, guild_id, channel_id, last_sent_at, last_error) "
        f"SELECT l.id, {guild}, l.discord_channel_id, l.discord_last_sent_at, l.discord_last_error FROM listeners l "
        f"WHERE l.discord_channel_id IS NOT NULL AND {guild} IS NOT NULL"
    )
    op.execute(f"UPDATE projects SET discord_send_guild_id = {FIRST.format(owner='projects.created_by')}")


def downgrade() -> None:
    row = "(SELECT c.{col} FROM listener_discord_channels c WHERE c.listener_id = listeners.id ORDER BY c.id LIMIT 1)"
    op.execute(
        f"UPDATE listeners SET discord_channel_id = {row.format(col='channel_id')}, discord_guild_id = {row.format(col='guild_id')}, "
        f"discord_last_sent_at = {row.format(col='last_sent_at')}, discord_last_error = {row.format(col='last_error')} "
        "WHERE id IN (SELECT listener_id FROM listener_discord_channels)"
    )
    # 新しい形で外した送り先は、前の列でも外す（写せなかった＝サーバーの分からない古い値はそのまま）
    op.execute(
        "UPDATE listeners SET discord_channel_id = NULL, discord_guild_id = NULL WHERE discord_channel_id IS NOT NULL "
        "AND id NOT IN (SELECT listener_id FROM listener_discord_channels) "
        f"AND COALESCE(discord_guild_id, {FIRST.format(owner='listeners.owner_id')}) IS NOT NULL"
    )
    op.drop_column("projects", "discord_send_guild_id")
    op.drop_index("ix_listener_discord_channels_listener_id", table_name="listener_discord_channels")
    op.drop_table("listener_discord_channels")
