"""
File model for uploaded files.
"""
from sqlalchemy import Column, Integer, String, DateTime, BigInteger, ForeignKey, Text, CheckConstraint
from sqlalchemy.orm import relationship
from sqlalchemy.sql import func
from app.database import Base


class File(Base):
    """File model for uploaded files (prizes)."""

    __tablename__ = "files"
    __table_args__ = (
        CheckConstraint("stock_quantity >= 0", name="ck_files_stock_quantity_non_negative"),
    )

    id = Column(Integer, primary_key=True, index=True)
    # 景品ファイルは配信者の持ち物（景品ライブラリ、2026-11-22）。どのイベントのガチャからでも使う
    owner_id = Column(Integer, ForeignKey("users.id"), nullable=False, index=True)
    # 最初に上げたイベント（記録だけ）。イベントを消しても景品は残り、ここが空になる
    project_id = Column(Integer, ForeignKey("projects.id"), nullable=True, index=True)
    filename = Column(String(255), nullable=False)  # Stored filename (UUID) or 'text_entry'
    original_name = Column(String(255), nullable=False)  # Original user filename or label
    file_path = Column(String(500), nullable=False)  # Full path to file or '' for text entries
    file_size = Column(BigInteger, nullable=False)  # Size in bytes (0 for text entries)
    mime_type = Column(String(100), nullable=True)
    uploaded_by = Column(Integer, ForeignKey("users.id"), nullable=False)
    file_type = Column(String(10), nullable=False, default='file')  # 'file' or 'text'
    text_content = Column(Text, nullable=True)  # Content for text entries (e.g. external DL link)
    stock_quantity = Column(Integer, nullable=True)  # NULL means unlimited stock
    # 景品の種類（アイコンリング・壁紙・ヘッダーなど）。上げた時に画面が縦横比から推定し、配信者が直せる。NULL = 未設定
    item_kind = Column(String(20), nullable=True)
    cost_yen = Column(Integer, nullable=True)  # 1 個あたりの発注原価（円）。NULL = 入れていない（B-6）
    transcript = Column(Text, nullable=True)  # 音声・動画の文字起こしテキスト（WCAG 2.2 SC 1.2.1）
    caption_path = Column(String(500), nullable=True)  # 動画の WebVTT 字幕ファイルパス（WCAG 2.2 SC 1.2.2）
    caption_lang = Column(String(16), nullable=True, default="ja")  # 字幕の言語コード（既定: ja）
    created_at = Column(DateTime(timezone=True), server_default=func.now())

    @property
    def has_caption(self) -> bool:
        return bool(self.caption_path)

    # Relationships
    project = relationship("Project", back_populates="files", lazy="raise")
    uploader = relationship("User", back_populates="uploaded_files", lazy="raise", foreign_keys=[uploaded_by])
    gacha_prizes = relationship("GachaPrize", back_populates="file", lazy="raise")

    def __repr__(self):
        return f"<File(id={self.id}, original_name={self.original_name}, file_type={self.file_type})>"


from sqlalchemy import event, select as _select  # noqa: E402


@event.listens_for(File, "before_insert")
def _owner_from_project(mapper, connection, target):
    """owner_id を渡さずに作った行は、イベントの配信者を持ち主にする（イベントも無ければ NOT NULL で止まる）。"""
    if target.owner_id is None and target.project_id is not None:
        from app.models.project import Project
        target.owner_id = connection.execute(_select(Project.created_by).where(Project.id == target.project_id)).scalar()
