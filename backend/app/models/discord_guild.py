"""配信者がつないだ Discord のサーバー（2026-11-22 利用者「複数」）。配信者 × サーバーで 1 行、カテゴリはサーバーごと。

users.discord_guild_id・discord_guild_name・discord_category_ids は前の形（1 つだけ）。消さずに残し、
読むときにまだ行が無ければ 1 行に移す（services/discord_guilds.guilds_of）。
"""
from sqlalchemy import JSON, Boolean, Column, DateTime, ForeignKey, Integer, String, UniqueConstraint
from sqlalchemy.sql import func

from app.database import Base


class DiscordGuild(Base):
    __tablename__ = "discord_guilds"
    __table_args__ = (UniqueConstraint("owner_id", "guild_id", name="uq_discord_guilds_owner_guild"),)

    id = Column(Integer, primary_key=True)
    owner_id = Column(Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    guild_id = Column(String(32), nullable=False)
    name = Column(String(100), nullable=True)
    category_ids = Column(JSON, nullable=True)  # 新しく作るチャンネルのカテゴリ（上から順）
    # チャンネルを選ぶときに表示するカテゴリ。null = 全部（今まで通り）、"none" = カテゴリなしのチャンネル
    visible_category_ids = Column(JSON, nullable=True)
    # 送る対象か（2026-11-24 有料化）。有効にできる数はプランで決まる（無料 2・300 は 3・500 は 5）
    enabled = Column(Boolean, nullable=False, default=True, server_default="1")
    created_at = Column(DateTime(timezone=True), server_default=func.now(), nullable=False)


class ListenerDiscordChannel(Base):
    """メンバーの送り先をサーバーごとに 1 つ（2026-11-23 利用者 案 A）。メンバー × サーバーで 1 行。
    どのサーバーに送るかはプロジェクトが選ぶ（projects.discord_send_guild_id）。
    listeners.discord_channel_id・discord_guild_id は前の形（1 つだけ）。消さずに残し、down で書き戻す。"""
    __tablename__ = "listener_discord_channels"
    __table_args__ = (UniqueConstraint("listener_id", "guild_id", name="uq_listener_discord_channels_listener_guild"),)

    id = Column(Integer, primary_key=True)
    listener_id = Column(Integer, ForeignKey("listeners.id", ondelete="CASCADE"), nullable=False, index=True)
    guild_id = Column(String(32), nullable=False)
    channel_id = Column(String(32), nullable=False)
    last_sent_at = Column(DateTime(timezone=True), nullable=True)
    last_error = Column(String(200), nullable=True)
    created_at = Column(DateTime(timezone=True), server_default=func.now(), nullable=False)
