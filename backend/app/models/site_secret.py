"""サイトの秘密の設定（2026-11-22）: super_admin が画面から入れる Discord の Bot トークンなど。

値は暗号化して持つ（services/site_secrets）。API は値を返さず、入っているかだけを返す。
"""
from sqlalchemy import Column, DateTime, String, Text
from sqlalchemy.sql import func

from app.database import Base


class SiteSecret(Base):
    __tablename__ = "site_secrets"

    key = Column(String(64), primary_key=True)
    value_enc = Column(Text, nullable=False)
    updated_at = Column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now(), nullable=False)
