"""ページの表示の数（#379）。1 ページ 1 日 1 行に足すだけで、誰が見たか（ユーザー ID・IP・UA）は持たない。"""
from sqlalchemy import Column, Date, Integer, Text

from app.database import Base


class PageViewDaily(Base):
    __tablename__ = "page_view_daily"

    page = Column(Text, primary_key=True)  # plan | checkout（申し込みの画面へ送った数）
    day = Column(Date, primary_key=True)  # 日本時間の日付
    count = Column(Integer, nullable=False, default=0)
