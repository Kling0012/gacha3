"""
File-related Pydantic schemas.
"""
import unicodedata
from datetime import datetime
from typing import Literal, Optional, List
from pydantic import BaseModel, Field, field_validator


# 景品の種類。推定の表は frontend/src/domain/prizeKind.ts（値はここと揃える）
ItemKind = Literal['icon_ring', 'wallpaper', 'header', 'print', 'voice', 'video', 'other']


class FileResponse(BaseModel):
    """Schema for file response."""
    id: int
    project_id: int | None = None  # 最初に上げたイベント（消したイベントなら空）
    owner_id: int | None = None
    filename: str
    original_name: str
    file_size: int
    mime_type: Optional[str] = None
    uploaded_by: int
    file_type: str = 'file'  # 'file' or 'text'
    text_content: Optional[str] = None
    stock_quantity: Optional[int] = None
    item_kind: Optional[str] = None
    cost_yen: Optional[int] = None
    transcript: Optional[str] = None
    has_caption: bool = False
    caption_lang: Optional[str] = None
    created_at: datetime

    class Config:
        from_attributes = True


class FileListSummary(BaseModel):
    """Summary metrics for all project files."""
    total_files: int
    uploaded_file_count: int
    text_entry_count: int
    total_bytes: int
    unlimited_stock_count: int
    out_of_stock_count: int


class FileListResponse(BaseModel):
    """Paginated file list response."""
    items: List[FileResponse]
    total: int
    page: int
    page_size: int
    pages: int
    summary: FileListSummary


class TextEntryCreate(BaseModel):
    """Schema for creating a text entry (external link etc.)."""
    label: str  # 表示名（景品名など）
    content: str  # テキスト内容（DLリンクなど）
    stock_quantity: Optional[int] = Field(None, ge=0)


class FileStockUpdate(BaseModel):
    """Schema for updating file stock. NULL means unlimited."""
    stock_quantity: Optional[int] = Field(None, ge=0)


class FileCostUpdate(BaseModel):
    """1 個あたりの発注原価（円）。NULL で入れていない状態に戻す。"""
    cost_yen: Optional[int] = Field(None, ge=0, le=10_000_000)


class FileKindUpdate(BaseModel):
    """景品の種類を変える。NULL で未設定に戻す。"""
    item_kind: Optional[ItemKind] = None


class FileTranscriptUpdate(BaseModel):
    """音声・動画の文字起こしを更新する。NULL または空文字でクリア。"""
    transcript: Optional[str] = Field(None, max_length=200_000)


class FileRename(BaseModel):
    """Schema for updating a file's display name."""
    original_name: str = Field(..., min_length=1, max_length=255)

    @field_validator("original_name", mode="before")
    @classmethod
    def validate_original_name(cls, value: object) -> object:
        if isinstance(value, str):
            if "/" in value or "\\" in value or any(
                unicodedata.category(char) == "Cc" for char in value
            ):
                raise ValueError("Name must not contain slashes or control characters")
            return value.strip()
        return value


class UploadEndpointResponse(BaseModel):
    """Issued direct-upload target for clients (URL発行)."""
    base_url: Optional[str] = None  # None = upload same-origin
    token: Optional[str] = None  # short-lived bearer token for the upload host
    expires_in: Optional[int] = None  # seconds until the token expires


class ChunkedUploadCreate(BaseModel):
    """チャンクアップロードセッション作成リクエスト。"""
    filename: str
    size: int
    content_type: Optional[str] = None
    stock_quantity: Optional[int] = Field(None, ge=0)
    item_kind: Optional[ItemKind] = None


class ChunkedUploadSessionResponse(BaseModel):
    """チャンクアップロードセッションの状態（作成時・再開用）。"""
    upload_id: str
    chunk_size: int
    total_chunks: int
    received: List[int]
