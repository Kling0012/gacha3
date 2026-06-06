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
    project_id = Column(Integer, ForeignKey("projects.id"), nullable=False, index=True)
    filename = Column(String(255), nullable=False)  # Stored filename (UUID) or 'text_entry'
    original_name = Column(String(255), nullable=False)  # Original user filename or label
    file_path = Column(String(500), nullable=False)  # Full path to file or '' for text entries
    file_size = Column(BigInteger, nullable=False)  # Size in bytes (0 for text entries)
    mime_type = Column(String(100), nullable=True)
    uploaded_by = Column(Integer, ForeignKey("users.id"), nullable=False)
    file_type = Column(String(10), nullable=False, default='file')  # 'file' or 'text'
    text_content = Column(Text, nullable=True)  # Content for text entries (e.g. external DL link)
    stock_quantity = Column(Integer, nullable=True)  # NULL means unlimited stock
    created_at = Column(DateTime(timezone=True), server_default=func.now())

    # Relationships
    project = relationship("Project", back_populates="files", lazy="selectin")
    uploader = relationship("User", back_populates="uploaded_files", lazy="selectin")
    gacha_prizes = relationship("GachaPrize", back_populates="file", lazy="selectin")

    def __repr__(self):
        return f"<File(id={self.id}, original_name={self.original_name}, file_type={self.file_type})>"
