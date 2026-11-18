"""
Gacha-related Pydantic schemas.
"""
from datetime import datetime
from typing import Optional, List
from pydantic import BaseModel, Field, model_validator


# ============== Gacha Prize Schemas ==============

class GachaPrizeBase(BaseModel):
    """Base gacha prize schema."""
    description: Optional[str] = None
    weight: int = Field(..., ge=1, description="比重（大きいほど当たりやすい） - WEIGHTモードでのみ使用")
    is_lose: bool = False
    lose_message: Optional[str] = None


class GachaPrizeCreate(GachaPrizeBase):
    """Schema for creating a gacha prize."""
    name: Optional[str] = Field(None, max_length=255)
    file_id: Optional[int] = None  # None for lose prizes
    tag_id: Optional[int] = None  # Prize tag (rarity)


class GachaPrizeUpdate(BaseModel):
    """Schema for updating a gacha prize."""
    name: Optional[str] = Field(None, min_length=1, max_length=255)
    description: Optional[str] = None
    weight: Optional[int] = Field(None, ge=1)
    is_lose: Optional[bool] = None
    lose_message: Optional[str] = None
    file_id: Optional[int] = None
    tag_id: Optional[int] = None


class GachaPrizeResponse(GachaPrizeBase):
    """Schema for gacha prize response."""
    id: int
    name: str = Field(..., min_length=1, max_length=255)
    gacha_set_id: int
    file_id: Optional[int] = None
    tag_id: Optional[int] = None
    tag: Optional[dict] = None  # {id, name, color, probability}
    created_at: datetime
    file: Optional[dict] = None
    calculated_probability: Optional[float] = None  # 計算後の実際の確率（%）

    class Config:
        from_attributes = True


# ============== Gacha Set Schemas ==============

class GachaSetBase(BaseModel):
    """Base gacha set schema."""
    name: str = Field(..., min_length=1, max_length=255)
    description: Optional[str] = None
    draw_mode: str = Field(
        default="repeatable",
        pattern="^(exhaustible_set|exhaustible_target|exhaustible|repeatable)$",
        description="抽選モード: exhaustible_set=引切型(セット), exhaustible_target=引切型(対象者), repeatable=重複型"
    )
    probability_mode: str = Field(
        default="weight",
        pattern="^(weight|fixed)$",
        description="確率モード: weight=重み付け相対確率, fixed=タグ確率・個別固定確率"
    )


class GachaSetCreate(GachaSetBase):
    """Schema for creating a gacha set."""
    pity_enabled: bool = False
    pity_count: Optional[int] = Field(None, ge=1, description="天井回数")
    milestone_enabled: bool = False
    milestone_count: Optional[int] = Field(None, ge=1)
    milestone_reward_file_id: Optional[int] = None

    @model_validator(mode="after")
    def validate_milestone_settings(self) -> "GachaSetCreate":
        if self.milestone_enabled and (
            self.milestone_count is None or self.milestone_reward_file_id is None
        ):
            raise ValueError("milestone_count and milestone_reward_file_id are required when milestone is enabled")
        return self


class GachaSetUpdate(BaseModel):
    """Schema for updating a gacha set."""
    name: Optional[str] = Field(None, min_length=1, max_length=255)
    description: Optional[str] = None
    draw_mode: Optional[str] = Field(
        None,
        pattern="^(exhaustible_set|exhaustible_target|exhaustible|repeatable)$",
        description="抽選モード: exhaustible_set=引切型(セット), exhaustible_target=引切型(対象者), repeatable=重複型"
    )
    probability_mode: Optional[str] = Field(
        None,
        pattern="^(weight|fixed)$",
        description="確率モード: weight=重み付け相対確率, fixed=タグ確率・個別固定確率"
    )
    pity_enabled: Optional[bool] = None
    pity_count: Optional[int] = Field(None, ge=1)
    milestone_enabled: Optional[bool] = None
    milestone_count: Optional[int] = Field(None, ge=1)
    milestone_reward_file_id: Optional[int] = None

    @model_validator(mode="after")
    def validate_milestone_settings(self) -> "GachaSetUpdate":
        if self.milestone_enabled and (
            self.milestone_count is None or self.milestone_reward_file_id is None
        ):
            raise ValueError("milestone_count and milestone_reward_file_id are required when milestone is enabled")
        return self


class GachaSetResponse(GachaSetBase):
    """Schema for gacha set response."""
    id: int
    project_id: int
    source_set_id: Optional[int] = None  # Original set if copied
    status: str
    pity_enabled: bool = False
    pity_count: Optional[int] = None
    milestone_enabled: bool = False
    milestone_count: Optional[int] = None
    milestone_reward_file_id: Optional[int] = None
    distributed_at: Optional[datetime] = None
    created_at: datetime
    prizes: List[GachaPrizeResponse] = []
    total_weight: Optional[int] = None
    roll_count: Optional[int] = None
    has_rolls: bool = False  # Whether this set has any rolls (for edit permission)
    can_edit: bool = True  # Whether this set can be edited
    probability_validation: Optional[dict] = None  # 確率バリデーション結果
    prizes_copied: Optional[int] = None  # コピー時にコピーした景品数

    class Config:
        from_attributes = True


class GachaSetListResponse(BaseModel):
    """Gacha set list response."""
    items: List[GachaSetResponse]
    total: int


class GachaSetCopyResponse(BaseModel):
    """Schema for gacha set copy response."""
    id: int
    project_id: int
    name: str
    description: Optional[str] = None
    draw_mode: str
    source_set_id: int
    status: str
    created_at: datetime
    prizes_copied: int

    class Config:
        from_attributes = True


# ============== Gacha Roll Schemas ==============

class GachaRollRequest(BaseModel):
    """Schema for gacha roll request."""
    target_id: int = Field(..., description="対象者ID")
    count: int = Field(..., ge=1, le=1000, description="ガチャを回す回数（1〜1000）")


class GachaRollResult(BaseModel):
    """Schema for single gacha roll result."""
    roll_number: int
    prize_id: int
    prize_name: str
    is_lose: bool
    is_pity: bool = False
    is_milestone: bool = False
    is_new: bool = True  # Whether this is a newly won prize (not already owned)
    file_id: Optional[int] = None
    lose_message: Optional[str] = None
    tag: Optional[dict] = None  # {id, name, color}
    prize: Optional[dict] = None  # {id, name, is_lose, lose_message}


class GachaRollResponse(BaseModel):
    """Schema for gacha roll response."""
    target_id: int
    target_name: str
    gacha_set_id: int
    gacha_set_name: str
    draw_mode: str
    total_rolls: int
    remaining_rolls: Optional[int] = None  # For exhaustible mode: remaining unique prizes
    exhausted: bool = False  # True if all prizes exhausted (exhaustible mode)
    is_pity: bool = False  # True if pity was triggered
    milestone_enabled: bool = False
    milestone_count: Optional[int] = None
    milestone_reward_file_id: Optional[int] = None
    milestone_file_ids: List[int] = []
    stock_out_prize_names: List[str] = []  # 在庫切れで候補外になった景品名
    all_prizes_out_of_stock: bool = False  # 当たり景品がすべて在庫切れか
    results: List[GachaRollResult]
    summary: dict


# ============== Distribution Schemas ==============

class DistributionResponse(BaseModel):
    """Schema for distribution response."""
    id: int
    project_id: int
    target_id: int
    file_ids: List[int]
    is_downloaded: bool
    downloaded_at: Optional[datetime] = None
    created_at: datetime
    updated_at: Optional[datetime] = None

    class Config:
        from_attributes = True


class FinalizeResponse(BaseModel):
    """Schema for finalize distribution response."""
    message: str
    distributions_created: int
    total_targets: int
    targets_with_prizes: int
    targets_without_prizes: int
