"""
Target-related Pydantic schemas.
"""
from datetime import datetime
from typing import Any, Dict, Optional, List
from pydantic import BaseModel, Field, model_validator


# ============== Target Schemas ==============

class DiscordForTarget(BaseModel):
    """リスナーを作るときの送り先（#114）。既存のチャンネルを選ぶか、新しく作るか。付けないなら送らない。"""
    channel_id: Optional[str] = Field(None, max_length=32, pattern=r"^\d+$")
    create: bool = False
    guild_id: Optional[str] = Field(None, max_length=32, pattern=r"^\d+$")  # 複数のサーバー（2026-11-22）。無ければ最初のサーバー

    @model_validator(mode="after")
    def one_of(self) -> "DiscordForTarget":
        if bool(self.channel_id) == bool(self.create):
            raise ValueError("既存のチャンネルを選ぶか、新しく作るかのどちらかにしてください")
        return self


class TargetCreate(BaseModel):
    """Schema for creating a target."""
    name: str = Field(..., min_length=1, max_length=255, description="対象者名")
    # Bot をつないだイベントだけ: 送り先の Discord チャンネル（#114）。無ければ付けない
    discord: Optional[DiscordForTarget] = None
    # 既にいる人（D1）をこのイベントに参加させるとき。無ければ新しい人を作る
    listener_id: Optional[int] = None


class TargetUpdate(BaseModel):
    """Schema for updating a target name."""
    name: str = Field(..., min_length=1, max_length=255, description="新しい対象者名")


class TargetResponse(BaseModel):
    """Schema for target response."""
    id: int
    project_id: int
    name: str
    dl_token: str
    dl_url: Optional[str] = None  # Full download URL (None if archived)
    share_url: Optional[str] = None  # 人に渡す短いリンク /s/{code}（アーカイブ済みは None）
    is_archived: bool
    archived_at: Optional[datetime] = None
    archived_name: Optional[str] = None
    receive_last_opened_at: Optional[datetime] = None
    created_at: datetime
    updated_at: Optional[datetime] = None
    prize_count: int = 0  # Number of prizes won
    file_count: int = 0   # Number of unique files won
    total_pt_spent: int = 0
    discord_channel_id: Optional[str] = None  # Bot の送り先（#114）。人（listeners）の値
    listener_id: Optional[int] = None  # 「人」（D1）
    stock_prize_count: int = 0  # 在庫を数える景品（リアグ）の当たりの個数（#276、一覧だけ）

    class Config:
        from_attributes = True


class TargetListResponse(BaseModel):
    """Target list response."""
    items: List[TargetResponse]
    total: int


class TargetRollRequest(BaseModel):
    """Schema for rolling gacha for a target."""
    target_id: int = Field(..., description="対象者ID")
    count: int = Field(..., ge=1, le=100, description="ガチャを回す回数（1〜100）")


class TargetRollResult(BaseModel):
    """Schema for single gacha roll result."""
    roll_number: int
    prize_id: int
    prize_name: str
    is_lose: bool
    file_id: Optional[int] = None
    lose_message: Optional[str] = None


class TargetRollResponse(BaseModel):
    """Schema for gacha roll response for target."""
    target_id: int
    target_name: str
    gacha_set_id: int
    gacha_set_name: str
    draw_mode: str
    total_rolls: int
    remaining_rolls: Optional[int] = None  # For exhaustible mode
    exhausted: bool = False  # True if all prizes exhausted
    results: List[TargetRollResult]
    summary: dict


# ============== Target DL Page Schemas ==============

class TargetDLFileResponse(BaseModel):
    """Schema for file in target's DL page."""
    id: int
    original_name: str
    file_size: int
    mime_type: Optional[str] = None
    item_kind: Optional[str] = None  # 景品の種類（受け取りページの「試着」に使う）
    won_at: Optional[datetime] = None  # None for common files
    gacha_set_name: Optional[str] = None  # None for common files
    gacha_set_id: Optional[int] = None  # None for common files
    tag_id: Optional[int] = None
    tag_name: Optional[str] = None
    tag_color: Optional[str] = None
    is_common: bool = False  # True if this is a common file (not from gacha)
    added_at: Optional[datetime] = None  # When common file was added
    transcript: Optional[str] = None
    has_caption: bool = False
    caption_lang: Optional[str] = None


class TargetDLTextEntryResponse(BaseModel):
    """Schema for text entry in target's DL page."""
    id: int
    original_name: str  # label
    text_content: str
    won_at: Optional[datetime] = None  # None for common entries
    gacha_set_name: Optional[str] = None  # None for common entries
    gacha_set_id: Optional[int] = None  # None for common entries
    tag_id: Optional[int] = None
    tag_name: Optional[str] = None
    tag_color: Optional[str] = None
    is_common: bool = False  # True if this is a common entry (not from gacha)
    added_at: Optional[datetime] = None  # When common entry was added


class TargetDLPendingResponse(BaseModel):
    """仮置き（ファイル未設定）の景品。受け取りページでは名前と「準備中」だけを出す。"""
    id: int  # -景品の id（ファイルの id と重ならない）
    original_name: str
    won_at: Optional[datetime] = None
    gacha_set_name: Optional[str] = None
    gacha_set_id: Optional[int] = None
    tag_id: Optional[int] = None
    tag_name: Optional[str] = None
    tag_color: Optional[str] = None


class TargetDLPageResponse(BaseModel):
    """Schema for target's download page."""
    target_name: str
    is_archived: bool
    files: List[TargetDLFileResponse]
    text_entries: List[TargetDLTextEntryResponse] = []
    pending_entries: List[TargetDLPendingResponse] = []  # 仮置き（古い読み手は知らない欄なので無視される）
    common_files: List[TargetDLFileResponse] = []  # Common files (not from gacha)
    common_text_entries: List[TargetDLTextEntryResponse] = []  # Common text entries
    total_files: int
    total_size: int
    # 排出率（配信者が「出す」にしたガチャだけ、#109）: [{gacha_set_id, tags: [{name, color, percent}], prizes: [{name, tag_name, tag_color, percent, is_lose}]}]
    rates: List[Dict[str, Any]] = []


# ============== Common File Management Schemas ==============

class CommonFileAdd(BaseModel):
    """Schema for adding a common file to a target."""
    file_id: int = Field(..., description="追加するファイルID")


class CommonFileRemove(BaseModel):
    """Schema for removing a common file from a target."""
    file_id: int = Field(..., description="削除するファイルID")

