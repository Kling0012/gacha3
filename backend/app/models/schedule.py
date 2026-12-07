"""配信予定の表 stream_schedules（#391）。足すだけの表で、アカウントを消すと一緒に消える。"""
from sqlalchemy import (
    JSON, Boolean, Column, Date, DateTime, ForeignKey, Integer, String, Time, true,
)
from sqlalchemy.sql import func

from app.database import Base


class StreamSchedule(Base):
    """配信予定。1 行 = 1 つの予定（1 回だけ・毎週の繰り返し）。"""
    __tablename__ = "stream_schedules"

    id = Column(Integer, primary_key=True)
    user_id = Column(Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    title = Column(String(100), nullable=False)
    kind = Column(String(10), nullable=False)  # once | weekly
    date = Column(Date, nullable=True)         # once の時
    weekdays = Column(JSON, nullable=True)     # weekly の時、月=0〜日=6 を複数
    starts_on = Column(Date, nullable=True)    # weekly の開始
    ends_on = Column(Date, nullable=True)      # weekly の終わり（NULL = 上限なし）
    start_time = Column(Time, nullable=False)
    end_time = Column(Time, nullable=False)    # 開始以下なら翌日に終わる
    timezone = Column(String(40), nullable=False, default="Asia/Tokyo", server_default="Asia/Tokyo")
    skip_dates = Column(JSON, nullable=True)   # 休む日
    is_public = Column(Boolean, nullable=False, default=True, server_default=true())
    created_at = Column(DateTime(timezone=True), server_default=func.now(), nullable=False)
    updated_at = Column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now(), nullable=False)
