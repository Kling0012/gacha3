"""配信者がつないだ Discord のサーバー（2026-11-22 利用者「複数」）。配信者 × サーバーで 1 行、カテゴリはサーバーごと。

users.discord_guild_id・discord_guild_name・discord_category_ids は前の形（1 つだけ）。消さずに残し、
読むときにまだ行が無ければ 1 行に移す（services/discord_guilds.guilds_of）。
"""
from sqlalchemy import JSON, Column, DateTime, ForeignKey, Integer, String, UniqueConstraint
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
    created_at = Column(DateTime(timezone=True), server_default=func.now(), nullable=False)
