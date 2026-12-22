"""
Gacha-related Pydantic schemas.
"""
from datetime import datetime
from typing import Any, Dict, Literal, Optional, List
from pydantic import BaseModel, Field, field_validator, model_validator


# ============== Gacha Prize Schemas ==============

class GachaPrizeBase(BaseModel):
    """Base gacha prize schema."""
    description: Optional[str] = None
    weight: int = Field(..., ge=0, description="比重（大きいほど当たりやすい。0 = ふだんは出ない） - WEIGHTモードでのみ使用")
    is_lose: bool = False
    lose_message: Optional[str] = None
    point_value: int = Field(0, ge=0)


class GachaPrizeCreate(GachaPrizeBase):
    """Schema for creating a gacha prize."""
    name: Optional[str] = Field(None, max_length=255)
    file_id: Optional[int] = None  # None for lose prizes
    tag_id: Optional[int] = None  # Prize tag (rarity)


class GachaPrizeUpdate(BaseModel):
    """Schema for updating a gacha prize."""
    name: Optional[str] = Field(None, min_length=1, max_length=255)
    description: Optional[str] = None
    weight: Optional[int] = Field(None, ge=0)
    is_lose: Optional[bool] = None
    lose_message: Optional[str] = None
    point_value: Optional[int] = Field(None, ge=0)
    file_id: Optional[int] = None
    tag_id: Optional[int] = None
    is_pickup: Optional[bool] = None  # 同じ等級の中で出やすくする（#381）。確率に効くので引いた後は変えられない
    comp_eligible: Optional[bool] = None  # コンプで渡す（#382）。引いた後も変えられる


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
    is_pending: bool = False  # 仮置きのまま（ファイル未設定）
    is_pickup: bool = False
    comp_eligible: bool = True

    class Config:
        from_attributes = True


class PrizeOverrideCreate(BaseModel):
    """メンバーごとのファイル（#383）: この人はこの景品でこのファイルを受け取る。"""
    target_id: int
    file_id: int


class PrizeOverrideResponse(BaseModel):
    id: int
    target_id: int
    target_name: str
    file_id: int
    file_name: str
    file_type: str


# ============== Gacha Set Schemas ==============

class Bundle(BaseModel):
    """まとめ買い: pt で rolls 連。"""
    pt: int = Field(..., ge=1)
    rolls: int = Field(..., ge=2, le=1000)


PITY_RULE_TYPES = {"per_draw", "every_n", "total_count", "total_pt"}


class PityRule(BaseModel):
    """Validation schema for a single pity rule."""

    type: str
    index: int = Field(..., ge=0)
    total_count: Optional[int] = Field(None, ge=1)
    n: Optional[int] = Field(None, ge=1)
    reward: Optional[str] = None
    every_n: Optional[int] = Field(None, ge=1)
    draw_count: Optional[int] = Field(None, ge=1)
    minimum_count: Optional[int] = Field(None, ge=0)
    prize_ids: Optional[List[int]] = None
    tag_ids: Optional[List[int]] = None
    include_haipos: bool = False  # 確定枠: 配ポスの無料分も連数に入れる（既定は入れない）

    @model_validator(mode="after")
    def validate_rule(self) -> "PityRule":
        if self.type not in PITY_RULE_TYPES:
            raise ValueError(f"unknown pity rule type: {self.type}")
        if self.type == "total_count" and self.total_count is None and self.n is None:
            raise ValueError("total_count is required for total_count pity rule")
        if self.reward is not None and self.reward != "choice":
            raise ValueError("only choice reward pity rules are supported")
        if self.type == "total_pt" and self.n is None:
            raise ValueError("n is required for total_pt pity rule")
        if self.reward == "choice" and self.type == "per_draw":
            raise ValueError("choice reward is not supported for per_draw")
        if self.type == "every_n" and self.every_n is None:
            raise ValueError("every_n is required for every_n pity rule")
        if self.type == "per_draw" and (self.draw_count is None or self.minimum_count is None):
            raise ValueError("draw_count and minimum_count are required for per_draw pity rule")
        return self


def _validate_pity_rules(value):
    if value is None:
        return value
    for rule in value:
        PityRule.model_validate(rule)
    return value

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


class TagSeed(BaseModel):
    """新しいガチャに最初から入れるレアリティ"""
    name: str = Field(..., min_length=1, max_length=100)
    color: Optional[str] = Field(None, max_length=7)
    probability: Optional[float] = Field(None, ge=0, le=100)
    sort_order: int = 0


class GachaSetCreate(GachaSetBase):
    """Schema for creating a gacha set."""
    # レアリティはガチャごと（2026-11-27）。渡さなければ、このイベントのいちばん新しいガチャの物を写す。
    # 渡せばその通りに作る（空の配列ならレアリティ無し）
    tags: Optional[List[TagSeed]] = Field(None, max_length=50)
    pity_enabled: bool = False
    pity_count: Optional[int] = Field(None, ge=1, description="天井回数")
    pity_counts_free: bool = False
    pity_rules: Optional[List[Dict[str, Any]]] = None
    point_ceiling_enabled: bool = False
    point_ceiling_count: Optional[int] = Field(None, ge=1)
    pt_per_roll: Optional[int] = Field(None, ge=1)
    bundle_count: Optional[int] = Field(None, ge=1, le=5)
    bundle_price: Optional[int] = None
    bundles: Optional[List[Bundle]] = Field(None, max_length=5)
    show_rates: Optional[bool] = None
    completion_pt: Optional[int] = Field(None, ge=1)
    free_roll_count: Optional[int] = Field(None, ge=1)
    discord_new_only: bool = False

    @field_validator("pity_rules")
    @classmethod
    def validate_pity_rules(cls, value):
        return _validate_pity_rules(value)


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
    pity_counts_free: Optional[bool] = None
    pity_rules: Optional[List[Dict[str, Any]]] = None
    point_ceiling_enabled: Optional[bool] = None
    point_ceiling_count: Optional[int] = Field(None, ge=1)
    pt_per_roll: Optional[int] = Field(None, ge=1)
    bundle_count: Optional[int] = Field(None, ge=1, le=5)
    bundle_price: Optional[int] = None
    bundles: Optional[List[Bundle]] = Field(None, max_length=5)
    show_rates: Optional[bool] = None
    completion_pt: Optional[int] = Field(None, ge=1)
    free_roll_count: Optional[int] = Field(None, ge=1)
    pickup_rate: Optional[Literal[150, 200, 300, 500]] = None  # ピックアップの倍率（百分率、#381）
    discord_new_only: Optional[bool] = None

    @field_validator("pity_rules")
    @classmethod
    def validate_pity_rules(cls, value):
        return _validate_pity_rules(value)


class GachaSetResponse(GachaSetBase):
    """Schema for gacha set response."""
    id: int
    project_id: int
    source_set_id: Optional[int] = None  # Original set if copied
    status: str
    pity_enabled: bool = False
    pity_count: Optional[int] = None
    pity_counts_free: bool = False
    pity_rules: Optional[List[Dict[str, Any]]] = None
    point_ceiling_enabled: bool = False
    point_ceiling_count: Optional[int] = None
    pt_per_roll: Optional[int] = None
    bundle_count: Optional[int] = None
    bundle_price: Optional[int] = None
    bundles: List[Dict[str, int]] = []
    show_rates: bool = False
    completion_pt: Optional[int] = None
    free_roll_count: int = 0
    pickup_rate: int = 200
    discord_new_only: bool = False
    distributed_at: Optional[datetime] = None
    sort_order: int = 0  # イベントの中の並び（#356）
    created_at: datetime
    prizes: List[GachaPrizeResponse] = []
    total_weight: Optional[int] = None
    roll_count: Optional[int] = None
    duplicate_count: int = 0  # リスナーごとの被り（当たり − 景品の種類）の合計
    has_rolls: bool = False  # Whether this set has any rolls (for edit permission)
    last_rolled_at: Optional[datetime] = None
    can_edit: bool = True  # Whether this set can be edited
    probability_validation: Optional[dict] = None  # 確率バリデーション結果
    prizes_copied: Optional[int] = None  # コピー時にコピーした景品数

    class Config:
        from_attributes = True


class GachaSetListResponse(BaseModel):
    """Gacha set list response."""
    items: List[GachaSetResponse]
    total: int
    status_counts: Dict[str, int] = {}


class GachaSetSummaryResponse(BaseModel):
    """Lightweight summary item for GET /projects/{project_id}/gacha-sets?view=summary."""
    id: int
    project_id: int
    name: str
    status: str
    draw_mode: str
    pt_per_roll: Optional[int] = None
    sort_order: int = 0
    created_at: datetime
    roll_count: int = 0
    last_rolled_at: Optional[datetime] = None
    prize_count: int
    win_prize_count: int


class GachaSetSummaryListResponse(BaseModel):
    """Summary gacha set list response."""
    items: List[GachaSetSummaryResponse]
    total: int
    status_counts: Dict[str, int] = {}


class GachaSetCopySourceResponse(BaseModel):
    """Lightweight copy-source item for GET /projects/{project_id}/gacha-sets/copy-sources."""
    id: int
    name: str
    project_id: int
    project_name: str
    draw_mode: str
    prize_count: int = 0


class GachaSetCopySourceListResponse(BaseModel):
    """Copy-source list response."""
    items: List[GachaSetCopySourceResponse]


class GachaSetBulkRequest(BaseModel):
    """Schema for bulk gacha set operations."""
    ids: List[int] = Field(..., min_length=1)
    action: str = Field(..., pattern="^(activate|deactivate|delete|move)$")
    to_project_id: Optional[int] = None


class GachaSetOrderRequest(BaseModel):
    """イベントのガチャの並び（#356）。そのイベントの全部のガチャの id をちょうど 1 回ずつ。"""
    ids: List[int]


class GachaPrizeOrderRequest(BaseModel):
    """ガチャの景品の表示順（#275）。そのガチャの全部の景品の id をちょうど 1 回ずつ。"""
    ids: List[int]


class GachaSetImportItem(BaseModel):
    gacha_set_id: int
    mode: Literal["move", "copy"]


class GachaSetImportRequest(BaseModel):
    """既存のガチャをイベントへ取り込む（#356）。move は単体のガチャ、copy はほかのイベントのガチャ。"""
    items: List[GachaSetImportItem] = Field(..., min_length=1, max_length=50)

    @model_validator(mode="after")
    def _no_duplicates(self) -> "GachaSetImportRequest":
        ids = [i.gacha_set_id for i in self.items]
        if len(ids) != len(set(ids)):
            raise ValueError("同じガチャが 2 回入っています")
        return self


class GachaPrizeBulkRequest(BaseModel):
    """Schema for bulk prize operations."""
    ids: List[int] = Field(..., min_length=1)
    rate: Optional[int] = Field(None, ge=0)
    tag_id: Optional[int] = None
    delete: bool = False


class GachaSetCopyRequest(BaseModel):
    """ガチャのコピーの入力。名前が無ければ「元の名前 のコピー」にする。名前は列と同じ 255 文字まで（#539）。"""
    name: Optional[str] = Field(None, max_length=255)
    draw_mode: Optional[str] = None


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

class GachaTestRollRequest(BaseModel):
    """試しに引く（D16）。target_id が無ければ name のまだいない人として引く（何も作らない）。"""
    target_id: Optional[int] = None
    name: Optional[str] = Field(None, max_length=40)
    count: Optional[int] = Field(None, ge=1)
    pt: Optional[int] = Field(None, ge=1, le=10_000_000)
    is_free_draw: bool = False
    haipos: bool = False
    comp: bool = False


class GachaRollRequest(BaseModel):
    """Schema for gacha roll request."""
    target_id: int = Field(..., description="対象者ID")
    count: Optional[int] = Field(None, ge=1, description="ガチャを回す回数（上限なし、引切型は残り回数まで）")
    pt: Optional[int] = Field(None, ge=1, le=10_000_000, description="消費pt（pt_per_roll があれば連数に換算、無ければ 1pt=1連）")
    is_free_draw: bool = False
    haipos: bool = False
    comp: bool = False
    use_balance: bool = False  # メンバーの pt の残高から消費する（A-3、残高までだけ）

    @model_validator(mode="after")
    def validate_roll_quantity(self) -> "GachaRollRequest":
        if self.comp:
            if self.count is not None or self.pt is not None:
                raise ValueError("comp 指定時は count と pt を指定できません")
            if self.haipos:
                # コンプでは配ポスの無料分を引かないので、一緒に送ると配ポスだけ使った扱いになる（#574）
                raise ValueError("コンプと配ポス特典は一緒に引けません。どちらか一方だけにしてください。")
            return self
        if self.haipos and self.count is None and self.pt is None:
            return self  # 配ポスの無料分だけ回す
        if (self.count is None) == (self.pt is None):
            raise ValueError("count または pt のどちらか一方を指定してください")
        return self


class DistributionBonusRequest(BaseModel):
    """Schema for using a distribution boss bonus."""

    target_id: int = Field(..., description="対象者ID")


class GachaRollResult(BaseModel):
    """Schema for single gacha roll result."""
    roll_number: int
    prize_id: int
    prize_name: str
    is_lose: bool
    is_pity: bool = False
    is_new: bool = True  # Whether this is a newly won prize (not already owned)
    file_id: Optional[int] = None
    lose_message: Optional[str] = None
    tag: Optional[dict] = None  # {id, name, color}
    prize: Optional[dict] = None  # {id, name, is_lose, lose_message}
    pity_rule_index: Optional[int] = None


class GachaPityGrantResponse(BaseModel):
    """A pity reward pending project-owner selection."""

    id: int
    gacha_set_id: int
    target_id: int
    gacha_prize_id: int
    status: str
    granted_at: Optional[datetime] = None
    created_at: Optional[datetime] = None


class GachaPityGrantListResponse(BaseModel):
    """Project-owner view of pending pity rewards."""

    items: List[GachaPityGrantResponse]
    total: int


class GachaPityGrantChooseRequest(BaseModel):
    """The prize selected for a pending pity reward."""

    prize_id: int


class GachaPityGrantChooseResponse(BaseModel):
    """Result of selecting a pending pity reward."""

    id: int
    gacha_set_id: int
    target_id: int
    gacha_prize_id: int
    status: str
    granted_at: Optional[datetime] = None


class GachaRollItem(BaseModel):
    """1 回の引きの結果を景品ごとにまとめた 1 行（2026-11-22 軽量化。1 連 1 個の一覧は ?detail=rolls の時だけ）。"""
    prize_id: Optional[int] = None
    prize_name: str
    is_lose: bool
    lose_message: Optional[str] = None
    file_id: Optional[int] = None
    tag: Optional[dict] = None
    count: int  # この景品が今回出た数（天井で出た分も含む）
    is_new: bool = False  # 今回はじめて持った景品か
    pity_count: int = 0  # そのうち天井で出た数
    pity_rule_indexes: List[int] = []


class GachaRollResponse(BaseModel):
    """Schema for gacha roll response."""
    target_id: Optional[int] = None  # 試しでまだいない人（D16）は None
    target_name: str
    dl_url: Optional[str] = None  # 受け取りリンク（試し回し・アーカイブ済みは None）
    share_url: Optional[str] = None  # 人に渡す短いリンク /s/{code}（dl_url と同じとき出る）
    gacha_set_id: int
    gacha_set_name: str
    draw_mode: str
    total_rolls: int
    pt_spent: int = 0
    pt_leftover: Optional[int] = None  # pt で回した時の余り
    paid_rolls: int = 0
    haipos_rolls: int = 0
    remaining_rolls: Optional[int] = None  # For exhaustible mode: remaining unique prizes
    exhausted: bool = False  # True if all prizes exhausted (exhaustible mode)
    is_pity: bool = False  # True if pity was triggered
    pity_pending: int = 0
    pity_choice_new: int = 0  # 今回の引きで出来た「好きな物と交換」の件数
    stock_out_prize_names: List[str] = []  # 在庫切れで候補外になった景品名
    all_prizes_out_of_stock: bool = False  # 当たり景品がすべて在庫切れか
    items: List[GachaRollItem] = []  # 景品ごとのまとめ（最初に出た順）
    results: Optional[List[GachaRollResult]] = None  # 1 連 1 個の一覧。?detail=rolls の時だけ
    summary: dict
    draw_id: Optional[int] = None
    balance_used: int = 0  # 残高から消費した pt（A-3）
    balance_short: int = 0  # 残高が足りなかった分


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
