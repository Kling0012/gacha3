"""Listener（「人」）: 配信者ごとのリスナー（D1、2026-11-21 利用者決定）。

targets は「その人がそのイベントに参加した記録」（受け取りリンク・記録はそのまま）。
名前で勝手にまとめない。まとめるのは配信者が選んだときだけ（targets.listener_id を寄せる）。
"""
import secrets

from sqlalchemy import Boolean, Column, DateTime, ForeignKey, Integer, String
from sqlalchemy.orm import relationship
from sqlalchemy.sql import func

from app.database import Base
from app.utils.short_code import new_short_code


class Listener(Base):
    __tablename__ = "listeners"

    id = Column(Integer, primary_key=True, index=True)
    owner_id = Column(Integer, ForeignKey("users.id"), nullable=False, index=True)
    name = Column(String(255), nullable=False)
    name_key = Column(String(255), nullable=False, index=True)  # 比べ方（services/names.name_key）
    # 全イベント分を 1 本で見る受け取りリンク（D2）
    dl_token = Column(String(64), unique=True, index=True, nullable=False)
    # 人に渡すときの短い別名（/s/{code}）
    short_code = Column(String(16), unique=True, index=True, nullable=False, default=new_short_code)
    # Discord の送り先（人に付く、D3。サーバーは users の側）
    discord_channel_id = Column(String(32), nullable=True)
    discord_guild_id = Column(String(32), nullable=True)  # そのチャンネルのサーバー（2026-11-22、前の行は空）
    discord_last_sent_at = Column(DateTime(timezone=True), nullable=True)
    discord_last_error = Column(String(200), nullable=True)
    is_archived = Column(Boolean, default=False, nullable=False)
    archived_at = Column(DateTime(timezone=True), nullable=True)
    created_at = Column(DateTime(timezone=True), server_default=func.now())
    updated_at = Column(DateTime(timezone=True), onupdate=func.now())

    targets = relationship("Target", back_populates="listener", lazy="raise")

    @staticmethod
    def generate_dl_token() -> str:
        return secrets.token_urlsafe(48)

    def rotate_dl_token(self) -> str:
        """人ごとの受け取りリンク（/dl/all/{dl_token}）と短い別名を作り直す。"""
        self.dl_token = self.generate_dl_token()
        self.short_code = new_short_code()
        return self.dl_token


class ListenerPtEntry(Base):
    """メンバーごとに配信者が登録する pt（2026-11-22 利用者「日付 時間 PT 数 メモ」）。引いた記録とは別に持つ。"""
    __tablename__ = "listener_pt_entries"

    id = Column(Integer, primary_key=True, index=True)
    listener_id = Column(Integer, ForeignKey("listeners.id", ondelete="CASCADE"), nullable=False, index=True)
    owner_id = Column(Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    occurred_at = Column(DateTime(timezone=True), nullable=False)
    pt = Column(Integer, nullable=False)  # 負は消費
    memo = Column(String(200), nullable=True)
    # 回したときの自動の消費（A-3）: どの引きの物か。その引きを取り消すと残高に数えない
    draw_id = Column(Integer, ForeignKey("gacha_draws.id", ondelete="SET NULL"), nullable=True, index=True)
    created_at = Column(DateTime(timezone=True), server_default=func.now())
    updated_at = Column(DateTime(timezone=True), onupdate=func.now())
