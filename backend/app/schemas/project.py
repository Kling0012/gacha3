"""
Project-related Pydantic schemas.
Simplified: Owner-based access control.
"""
from datetime import datetime
from typing import Any, Dict, Optional, List, Literal

from pydantic import BaseModel, Field, model_validator

from app.schemas.gacha import MAX_TEST_ROLL_COUNT


# ============== Project Schemas ==============

class ProjectBase(BaseModel):
    """Base project schema."""
    name: str = Field(..., min_length=1, max_length=255)
    description: Optional[str] = None


class ProjectCreate(ProjectBase):
    """Schema for creating a project."""
    is_public: bool = False
    password: Optional[str] = None
    allow_search: bool = False


class ProjectUpdate(BaseModel):
    """Schema for updating a project."""
    name: Optional[str] = Field(None, min_length=1, max_length=255)
    description: Optional[str] = None
    is_public: Optional[bool] = None
    password: Optional[str] = None
    allow_search: Optional[bool] = None
    pinned: Optional[bool] = None


class ProjectResponse(ProjectBase):
    """Schema for project response."""
    id: int
    is_public: bool
    has_password: bool
    allow_search: bool
    created_by: int
    status: str
    created_at: datetime
    target_count: int = 0  # Active targets
    gacha_set_count: int = 0
    is_owner: bool = False
    pinned: bool = False
    last_used_at: Optional[datetime] = None

    class Config:
        from_attributes = True


class ProjectListResponse(BaseModel):
    """Paginated project list response."""
    items: List[ProjectResponse]
    total: int
    page: int
    page_size: int
    pages: int


class LocalImportListener(BaseModel):
    name: str = Field(..., min_length=1, max_length=255)

    class Config:
        extra = "forbid"


class LocalImportPrize(BaseModel):
    name: str = Field(..., min_length=1, max_length=255)
    weight: int = Field(..., gt=0)
    is_lose: bool
    file_id: int = Field(..., gt=0)

    class Config:
        extra = "forbid"


class LocalImportGacha(BaseModel):
    name: str = Field(..., min_length=1, max_length=255)
    draw_mode: Literal["exhaustible", "exhaustible_set", "exhaustible_target", "repeatable"]
    probability_mode: Literal["weight", "fixed"]
    pity_enabled: bool
    pity_count: Optional[int] = None
    prizes: List[LocalImportPrize] = Field(..., min_length=1)

    @model_validator(mode="after")
    def validate_pity_settings(self) -> "LocalImportGacha":
        if self.pity_enabled and (self.pity_count is None or self.pity_count <= 0):
            raise ValueError("pity_count must be positive when pity is enabled")
        return self

    class Config:
        extra = "forbid"


class LocalImportPayload(BaseModel):
    format: Literal["gacha3-local"]
    version: Literal[1]
    listeners: List[LocalImportListener] = Field(..., min_length=1)
    gachas: List[LocalImportGacha] = Field(..., min_length=1)

    class Config:
        extra = "forbid"


class LocalProjectImportProject(BaseModel):
    name: str = Field(..., min_length=1, max_length=255)
    description: Optional[str] = None
    is_public: bool = False
    allow_search: bool = False

    class Config:
        extra = "forbid"


class LocalProjectImportTag(BaseModel):
    local_id: str = Field(..., min_length=1)
    name: str = Field(..., min_length=1, max_length=100)
    color: Optional[str] = None
    probability: Optional[float] = None
    sort_order: int = 0

    class Config:
        extra = "forbid"


class LocalProjectImportListener(BaseModel):
    local_id: str = Field(..., min_length=1)
    name: str = Field(..., min_length=1, max_length=255)

    class Config:
        extra = "forbid"


class LocalProjectImportPrize(BaseModel):
    local_id: str = Field(..., min_length=1)
    tag_local_id: Optional[str] = None
    name: str = Field(..., min_length=1, max_length=255)
    description: Optional[str] = None
    weight: int = Field(..., ge=0)  # 0 = ふだんは出ない（天井で名指しすれば出る）
    is_lose: bool
    lose_message: Optional[str] = None
    point_value: int = 0
    stock_quantity: Optional[int] = Field(None, ge=0)

    class Config:
        extra = "forbid"


class LocalProjectImportGacha(BaseModel):
    local_id: str = Field(..., min_length=1)
    name: str = Field(..., min_length=1, max_length=255)
    description: Optional[str] = None
    draw_mode: Literal["exhaustible_set", "exhaustible_target", "repeatable"]
    probability_mode: Literal["weight", "fixed"]
    pity_enabled: bool
    pity_count: Optional[int] = None
    point_ceiling_enabled: bool = False
    point_ceiling_count: Optional[int] = None
    # pt の設定（GachaSet と同じ名前）と天井の決まり。pity_rules の中の参照は
    # tag_local_ids・prize_local_ids で書く（取り込みでサーバーの id に換える）。
    pt_per_roll: Optional[int] = Field(None, ge=1)
    bundle_count: Optional[int] = Field(None, ge=2, le=1000)
    bundle_price: Optional[int] = Field(None, ge=1)
    bundles: Optional[List[Dict[str, int]]] = None  # [{pt, rolls}] 最大 5 個
    completion_pt: Optional[int] = Field(None, ge=1)
    free_roll_count: Optional[int] = Field(None, ge=1, le=MAX_TEST_ROLL_COUNT)
    pity_rules: Optional[List[Dict[str, Any]]] = None
    activate: bool = False  # true なら取り込んだ直後から回せる（active）
    prizes: List[LocalProjectImportPrize] = Field(default_factory=list)  # 景品 0 個のガチャも下書きとして取り込む

    @model_validator(mode="after")
    def validate_conditional_counts(self) -> "LocalProjectImportGacha":
        if self.pity_enabled and (self.pity_count is None or self.pity_count <= 0):
            raise ValueError("pity_count must be positive when pity is enabled")
        if self.point_ceiling_enabled and (
            self.point_ceiling_count is None or self.point_ceiling_count <= 0
        ):
            raise ValueError(
                "point_ceiling_count must be positive when point ceiling is enabled"
            )
        return self

    class Config:
        extra = "forbid"


class LocalProjectImportDrawResult(BaseModel):
    prize_local_id: Optional[str] = None  # None = 好きな物と交換（交換待ちとして取り込む）
    is_pity: bool = False

    class Config:
        extra = "ignore"


class LocalProjectImportDraw(BaseModel):
    local_id: str = Field(..., min_length=1)
    gacha_local_id: str = Field(..., min_length=1)
    listener_local_id: str = Field(..., min_length=1)
    kind: Literal["count", "pt", "comp"] = "count"
    pt_spent: int = Field(0, ge=0)
    at: Optional[datetime] = None
    results: List[LocalProjectImportDrawResult] = Field(default_factory=list)
    # results の並び: 先頭 paid_rolls 個が有料、次の haipos_rolls 個が配ポスの無料分、残りは天井のおまけ（#228）。無い古い形は今まで通り
    paid_rolls: Optional[int] = Field(None, ge=0)
    haipos_rolls: Optional[int] = Field(None, ge=0)

    class Config:
        extra = "ignore"


class LocalProjectImportTally(BaseModel):
    """記録から消えた分の累計（#228）。端末の他の欄（rolls など）は受け流す。"""
    paid: int = Field(0, ge=0)
    pt: int = Field(0, ge=0)  # 端末の pt（コンプの pt を含まない）
    comp_pt: int = Field(0, ge=0)  # コンプの pt。累計 pt の天井には数えない（#560）
    haipos: int = Field(0, ge=0)
    prizes: Dict[str, int] = Field(default_factory=dict)

    @model_validator(mode="after")
    def validate_prize_counts(self) -> "LocalProjectImportTally":
        if any(n < 0 for n in self.prizes.values()):
            raise ValueError("prize counts must be >= 0")
        return self

    class Config:
        extra = "ignore"


class LocalProjectImportPayload(BaseModel):
    format: Literal["gacha3-local"]
    version: Literal[1]
    project: LocalProjectImportProject
    tags: List[LocalProjectImportTag]
    listeners: List[LocalProjectImportListener]
    gachas: List[LocalProjectImportGacha]
    draws: List[LocalProjectImportDraw] = Field(default_factory=list, max_length=1000)
    # 記録から消えた分の累計（#228）: {ガチャ local: {リスナー local: 累計}}。無ければ記録だけから数える
    tallies: Optional[Dict[str, Dict[str, LocalProjectImportTally]]] = None
    with_text_prizes: bool = False  # true なら当たりの景品ごとに名前のテキスト景品を作る（受け取りページに出す）
    # この端末の目印（#123-4）。端末で出した受け取りリンク（POST /api/local-links）があれば、取り込んだリスナーへ引き継ぐ
    device_key: Optional[str] = Field(None, min_length=8, max_length=64, pattern=r"^[A-Za-z0-9_-]+$")

    @model_validator(mode="after")
    def validate_unique_local_ids(self) -> "LocalProjectImportPayload":
        for field_name, values in (
            ("tags", self.tags),
            ("listeners", self.listeners),
            ("gachas", self.gachas),
        ):
            local_ids = [value.local_id for value in values]
            if len(local_ids) != len(set(local_ids)):
                raise ValueError(f"duplicate {field_name} local_id")

        prize_local_ids = [
            prize.local_id for gacha in self.gachas for prize in gacha.prizes
        ]
        if len(prize_local_ids) != len(set(prize_local_ids)):
            raise ValueError("duplicate prizes local_id")
        return self

    class Config:
        extra = "forbid"
