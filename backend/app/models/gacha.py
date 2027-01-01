"""
Gacha-related models: GachaSet, GachaPrize, GachaDraw, GachaRoll.
"""
from sqlalchemy import Column, Integer, String, DateTime, Boolean, Text, ForeignKey, Numeric, JSON, UniqueConstraint, Index, false
from sqlalchemy.orm import relationship
from sqlalchemy.sql import func
from app.database import Base
import enum


class GachaSetStatus(str, enum.Enum):
    """Gacha set status."""
    DRAFT = "draft"  # Still being configured
    ACTIVE = "active"  # Ready for rolling
    DISTRIBUTED = "distributed"  # Finalized and distributed


class DrawMode(str, enum.Enum):
    """Gacha draw mode."""
    EXHAUSTIBLE = "exhaustible"  # Legacy alias for exhaustible_set (後方互換)
    EXHAUSTIBLE_SET = "exhaustible_set"  # No duplicate prizes in whole set (引切型/セット)
    EXHAUSTIBLE_TARGET = "exhaustible_target"  # No duplicate prizes per target (引切型/対象者)
    REPEATABLE = "repeatable"  # Allow duplicates (重複型)


class ProbabilityMode(str, enum.Enum):
    """Probability calculation mode."""
    WEIGHT = "weight"  # Weightを使用した相対確率
    FIXED = "fixed"  # タグ確率・個別固定確率を使用した絶対確率


class GachaSet(Base):
    """Gacha set containing prizes with weights."""

    __tablename__ = "gacha_sets"

    id = Column(Integer, primary_key=True, index=True)
    project_id = Column(Integer, ForeignKey("projects.id"), nullable=False, index=True)
    name = Column(String(255), nullable=False)
    description = Column(Text, nullable=True)
    draw_mode = Column(
        String(20),
        default=DrawMode.REPEATABLE.value,
        nullable=False
    )  # exhaustible_set / exhaustible_target / repeatable
    probability_mode = Column(
        String(20),
        default=ProbabilityMode.WEIGHT.value,
        nullable=False
    )  # weight / fixed
    source_set_id = Column(Integer, ForeignKey("gacha_sets.id"), nullable=True)  # Original set if copied
    status = Column(
        String(20),
        default=GachaSetStatus.DRAFT.value,
        nullable=False
    )
    pity_enabled = Column(Boolean, default=False, nullable=False)  # 天井機能ON/OFF
    pity_count = Column(Integer, nullable=True)  # 天井回数
    pity_rules = Column(JSON, nullable=True)  # 天井ルール
    pity_counts_free = Column(Boolean, default=False, nullable=False, server_default="0")  # 天井の累計に配ポスの無料分を含める
    point_ceiling_enabled = Column(Boolean, default=False, nullable=False)
    point_ceiling_count = Column(Integer, nullable=True)
    pt_per_roll = Column(Integer, nullable=True)
    bundle_count = Column(Integer, nullable=True)
    bundle_price = Column(Integer, nullable=True)
    show_rates = Column(Boolean, default=False, nullable=False, server_default="0")  # 受け取りページに排出率を出す（#109）
    bundles = Column(JSON, nullable=True)  # まとめ買い [{pt, rolls}]（最大 5 個）。bundle_count/price は 1 個目の旧い形
    completion_pt = Column(Integer, nullable=True)
    pickup_rate = Column(Integer, default=200, nullable=False, server_default="200")  # ピックアップの倍率（百分率、#381）
    free_roll_count = Column(Integer, default=0, nullable=False)
    distributed_at = Column(DateTime(timezone=True), nullable=True)
    # イベントの中の並び（#356）。小さい順。作った時は before_insert でイベントの最後
    sort_order = Column(Integer, nullable=False, server_default="0")
    # Discord の個人チャンネルには今回初めて取った景品だけを送る
    discord_new_only = Column(Boolean, nullable=False, default=False, server_default=false())
    created_at = Column(DateTime(timezone=True), server_default=func.now())
    updated_at = Column(DateTime(timezone=True), onupdate=func.now())

    # Relationships
    project = relationship("Project", back_populates="gacha_sets", lazy="selectin")
    prizes = relationship("GachaPrize", back_populates="gacha_set", lazy="selectin", order_by="GachaPrize.weight.desc()")
    rolls = relationship("GachaRoll", back_populates="gacha_set", lazy="raise")
    distributions = relationship("Distribution", back_populates="gacha_set", lazy="raise")
    source_set = relationship("GachaSet", remote_side=[id], lazy="raise", foreign_keys=[source_set_id])

    @property
    def is_exhaustible(self) -> bool:
        """Check if this gacha set is exhaustible mode."""
        return self.is_exhaustible_set or self.is_exhaustible_target

    @property
    def is_exhaustible_set(self) -> bool:
        """Check if this gacha set is set-based exhaustible mode."""
        return self.draw_mode in [DrawMode.EXHAUSTIBLE_SET.value, "exhaustible"]

    @property
    def is_exhaustible_target(self) -> bool:
        """Check if this gacha set is target-based exhaustible mode."""
        return self.draw_mode == DrawMode.EXHAUSTIBLE_TARGET.value

    @property
    def is_fixed_probability(self) -> bool:
        """Check if this gacha set uses fixed probability mode."""
        return self.probability_mode == ProbabilityMode.FIXED.value

    @property
    def has_rolls(self) -> bool:
        """Check if this gacha set has any rolls (used for edit permission)."""
        return len(self.rolls) > 0

    def __repr__(self):
        return f"<GachaSet(id={self.id}, name={self.name}, draw_mode={self.draw_mode}, probability_mode={self.probability_mode})>"


class GachaPrize(Base):
    """Prize within a gacha set with weight for probability calculation."""

    __tablename__ = "gacha_prizes"

    id = Column(Integer, primary_key=True, index=True)
    gacha_set_id = Column(Integer, ForeignKey("gacha_sets.id"), nullable=False, index=True)
    file_id = Column(Integer, ForeignKey("files.id"), nullable=True)  # NULL for lose prize
    tag_id = Column(Integer, ForeignKey("prize_tags.id"), nullable=True)  # Prize tag (rarity)
    name = Column(String(255), nullable=False)
    description = Column(Text, nullable=True)
    weight = Column(Integer, nullable=False, default=1)  # Weightモード用: 大きいほど当たりやすい

    is_lose = Column(Boolean, default=False, nullable=False)
    lose_message = Column(Text, nullable=True)  # Message shown when losing
    point_value = Column(Integer, default=0, nullable=False)
    # 仮置き: ファイル無しで作った当たりの景品。ファイルが無い間、受け取りページで「準備中」と出す。
    # 古い作りのファイル無しの景品は false のまま（見え方を変えない）
    is_placeholder = Column(Boolean, default=False, nullable=False, server_default="false")
    is_pickup = Column(Boolean, default=False, nullable=False, server_default="false")  # 同じ等級の中で出やすくする（#381）
    comp_eligible = Column(Boolean, default=True, nullable=False, server_default="true")  # コンプで渡す（#382）
    sort_order = Column(Integer, nullable=True)  # 表示順（#275）。NULL は今の並び。抽選の並びには使わない
    created_at = Column(DateTime(timezone=True), server_default=func.now())

    # Relationships
    gacha_set = relationship("GachaSet", back_populates="prizes", lazy="raise")
    file = relationship("File", back_populates="gacha_prizes", lazy="selectin")
    tag = relationship("PrizeTag", back_populates="prizes", lazy="selectin")
    rolls = relationship("GachaRoll", back_populates="prize", lazy="raise")

    @property
    def has_file(self) -> bool:
        """Check if this prize has an associated file."""
        return not self.is_lose and self.file_id is not None

    @property
    def is_pending(self) -> bool:
        """仮置きのまま（ファイルがまだ設定されていない）か。"""
        return bool(self.is_placeholder) and not self.is_lose and self.file_id is None

def __repr__(self):
          return f"<GachaPrize(id={self.id}, name={self.name}, weight={self.weight})>"


def prize_display_key(p: "GachaPrize") -> tuple:
    """表示の並び（#275）: 並び順の無い物は最後, 並び順, 重みの大きい順, id。"""
    return (p.sort_order is None, p.sort_order or 0, -p.weight, p.id)


def in_display_order(prizes) -> list:
    """1 つのガチャの景品を表示の並びにする。並び順を 1 つも持たなければ渡された順（GachaSet.prizes の重みの大きい順）のまま。
    抽選は GachaSet.prizes の順で引くので、抽選の処理には使わない。"""
    prizes = list(prizes)
    return sorted(prizes, key=prize_display_key) if any(p.sort_order is not None for p in prizes) else prizes


class GachaDraw(Base):
    """Single draw request containing multiple gacha rolls."""

    __tablename__ = "gacha_draws"

    id = Column(Integer, primary_key=True, index=True)
    gacha_set_id = Column(Integer, ForeignKey("gacha_sets.id"), nullable=False, index=True)
    target_id = Column(Integer, ForeignKey("targets.id"), nullable=False, index=True)
    kind = Column(String(16), nullable=True)
    local_id = Column(String(64), nullable=True, index=True)  # 端末の Draw.local_id（同じ引きを二度入れない）
    created_at = Column(DateTime(timezone=True), server_default=func.now(), nullable=False)
    # 1 回の引きを 1 行で持つ形（2026-11-22、利用者 14:37・20:15）。seq が空なら古い形（gacha_rolls に 1 連 1 行）。
    # seq = {"v":1, "p":[景品 ID の表], "i":[引いた順の表の番号], "f":{"順番": 印}, "pt":{"順番": pt}}
    #   印は 1=天井 2=無料 4=コンプ。f・pt は 0 でない所だけ。roll_number は first_roll + 順番。
    # 取り消し（A-1、2026-11-22）: 消さずに印を付ける。印のある引きは集計・受け取り・天井・引切・pt に入らない
    voided_at = Column(DateTime(timezone=True), nullable=True)
    voided_by = Column(Integer, ForeignKey("users.id"), nullable=True)
    seq = Column(JSON(none_as_null=True), nullable=True)  # None は SQL の NULL（JSON の null にしない）
    first_roll = Column(Integer, nullable=True)
    roll_count = Column(Integer, nullable=True)
    pt_total = Column(Integer, nullable=True)

    rolls = relationship("GachaRoll", back_populates="draw", lazy="raise")
    items = relationship("GachaDrawItem", back_populates="draw", lazy="raise")

    @property
    def is_compact(self) -> bool:
        return self.seq is not None

    def __repr__(self):
        return f"<GachaDraw(id={self.id}, gacha_set_id={self.gacha_set_id}, target_id={self.target_id})>"


class GachaDrawItem(Base):
    """1 回の引きの、景品ごと（と印ごと）の個数。集計はこの表の count を足す（2026-11-22）。"""

    __tablename__ = "gacha_draw_items"
    __table_args__ = (Index("ix_gacha_draw_items_set_target", "gacha_set_id", "target_id"),)

    id = Column(Integer, primary_key=True)
    draw_id = Column(Integer, ForeignKey("gacha_draws.id"), nullable=False, index=True)
    gacha_set_id = Column(Integer, ForeignKey("gacha_sets.id"), nullable=False)
    target_id = Column(Integer, ForeignKey("targets.id"), nullable=False, index=True)
    gacha_prize_id = Column(Integer, ForeignKey("gacha_prizes.id"), nullable=False)
    is_pity = Column(Boolean, default=False, nullable=False)
    is_free_draw = Column(Boolean, default=False, nullable=False)
    is_comp = Column(Boolean, default=False, nullable=False)
    # 確定枠（per_draw）で中身を置き換えた有料の行（is_pity と一緒に立つ）。天井の累計に数える（#124-5）
    is_swap = Column(Boolean, default=False, nullable=False, server_default=false())
    count = Column(Integer, nullable=False)
    pt_spent = Column(Integer, default=0, nullable=False)
    created_at = Column(DateTime(timezone=True), nullable=False)

    draw = relationship("GachaDraw", back_populates="items", lazy="raise")

    def __repr__(self):
        return f"<GachaDrawItem(draw_id={self.draw_id}, prize_id={self.gacha_prize_id}, count={self.count})>"


class GachaTargetTally(Base):
    """端末からの取り込みで持ってくる「記録から消えた分」の累計（#228）。ガチャ×リスナーで 1 行。
    天井の累計・pt・配ポス・在庫・引切の数えは「記録＋この開始値」。記録の一覧・履歴・集計には出さない。"""

    __tablename__ = "gacha_target_tallies"
    __table_args__ = (UniqueConstraint("gacha_set_id", "target_id", name="uq_gacha_target_tallies_set_target"),)

    id = Column(Integer, primary_key=True)
    gacha_set_id = Column(Integer, ForeignKey("gacha_sets.id", ondelete="CASCADE"), nullable=False, index=True)
    target_id = Column(Integer, ForeignKey("targets.id", ondelete="CASCADE"), nullable=False, index=True)
    paid_rolls = Column(Integer, default=0, nullable=False, server_default="0")
    pt_spent = Column(Integer, default=0, nullable=False, server_default="0")  # サーバーの定義（コンプの pt を含む）
    haipos_used = Column(Boolean, default=False, nullable=False, server_default=false())
    prizes = Column(JSON, default=dict, nullable=False)  # {景品の id 文字列: 出た数}（0 は省く）
    source = Column(String(32), default="local_import", nullable=False, server_default="local_import")
    created_at = Column(DateTime(timezone=True), server_default=func.now(), nullable=False)

    def __repr__(self):
        return f"<GachaTargetTally(gacha_set_id={self.gacha_set_id}, target_id={self.target_id}, paid_rolls={self.paid_rolls})>"


class PrizeFileOverride(Base):
    """メンバーごとのファイル（#383）。その人がこの景品で受け取るファイルを景品のファイルから差し替える。
    解決は services/prize_override.py の 1 か所。景品・メンバー・ファイルを消すと一緒に消える。"""

    __tablename__ = "prize_file_overrides"
    __table_args__ = (UniqueConstraint("gacha_prize_id", "target_id", name="uq_prize_file_overrides_prize_target"),)

    id = Column(Integer, primary_key=True)
    gacha_prize_id = Column(Integer, ForeignKey("gacha_prizes.id", ondelete="CASCADE"), nullable=False, index=True)
    target_id = Column(Integer, ForeignKey("targets.id", ondelete="CASCADE"), nullable=False, index=True)
    file_id = Column(Integer, ForeignKey("files.id", ondelete="CASCADE"), nullable=False)
    created_at = Column(DateTime(timezone=True), server_default=func.now(), nullable=False)


class GachaRoll(Base):
    """Individual gacha roll record."""

    __tablename__ = "gacha_rolls"
    # 回すたびの数え（その人のそのガチャ）と履歴のための複合索引（#167）
    __table_args__ = (Index("ix_gacha_rolls_set_target", "gacha_set_id", "target_id"),)

    id = Column(Integer, primary_key=True, index=True)
    gacha_set_id = Column(Integer, ForeignKey("gacha_sets.id"), nullable=False, index=True)
    target_id = Column(Integer, ForeignKey("targets.id"), nullable=False, index=True)
    gacha_prize_id = Column(Integer, ForeignKey("gacha_prizes.id"), nullable=False)
    roll_number = Column(Integer, nullable=False)  # Roll number within the set for this target
    is_pity = Column(Boolean, default=False, nullable=False)  # True if triggered by pity (天井)
    is_free_draw = Column(Boolean, default=False, nullable=False)
    is_comp = Column(Boolean, default=False, nullable=False, server_default="0")  # コンプリートガチャ
    pt_spent = Column(Integer, default=0, nullable=False, server_default="0")
    draw_id = Column(Integer, ForeignKey("gacha_draws.id"), nullable=True, index=True)
    rolled_at = Column(DateTime(timezone=True), server_default=func.now())
    # 履歴から直したとき、古い 1 連 1 行には消さずに印を付け、直した後の中身は新しい形で持つ（A-1）
    voided_at = Column(DateTime(timezone=True), nullable=True)

    # Relationships
    gacha_set = relationship("GachaSet", back_populates="rolls", lazy="raise")
    target = relationship("Target", back_populates="gacha_rolls", lazy="selectin")
    prize = relationship("GachaPrize", back_populates="rolls", lazy="selectin")
    draw = relationship("GachaDraw", back_populates="rolls", lazy="raise")

    def __repr__(self):
        return f"<GachaRoll(id={self.id}, target_id={self.target_id}, prize_id={self.gacha_prize_id})>"


class GachaDrawLog(Base):
    """履歴から直した操作の記録（A-1: 取り消し・戻す・個数・譲渡・変換・再送信）。誰がいつ何をしたか。"""

    __tablename__ = "gacha_draw_logs"

    id = Column(Integer, primary_key=True)
    project_id = Column(Integer, ForeignKey("projects.id"), nullable=False, index=True)
    draw_id = Column(Integer, ForeignKey("gacha_draws.id"), nullable=True, index=True)
    roll_id = Column(Integer, ForeignKey("gacha_rolls.id"), nullable=True)
    target_id = Column(Integer, ForeignKey("targets.id"), nullable=True)
    action = Column(String(20), nullable=False)
    detail = Column(JSON, nullable=True)
    user_id = Column(Integer, ForeignKey("users.id"), nullable=True)
    created_at = Column(DateTime(timezone=True), server_default=func.now(), nullable=False)


class DeferredPityGrant(Base):
    """Pity prize that could not be granted because its file was out of stock."""

    __tablename__ = "deferred_pity_grants"
    __table_args__ = (
        UniqueConstraint(
            "gacha_set_id",
            "target_id",
            "gacha_prize_id",
            name="uq_deferred_pity_grants_target_prize",
        ),
    )

    id = Column(Integer, primary_key=True, index=True)
    gacha_set_id = Column(Integer, ForeignKey("gacha_sets.id"), nullable=False, index=True)
    target_id = Column(Integer, ForeignKey("targets.id"), nullable=False, index=True)
    gacha_prize_id = Column(Integer, ForeignKey("gacha_prizes.id"), nullable=False, index=True)
    # pending → granted。権利を作った引きを取り消すと voided、戻すと pending（#445）
    status = Column(String(20), default="pending", nullable=False, server_default="pending")
    # この権利を作った引き（gacha_draws.id）。前からの行は NULL。引きを消す経路が多いので外部キーにはしない
    draw_id = Column(Integer, nullable=True, index=True)
    # 持ち越しを渡した引き（kind="pity"）。取り消すと持ち越しを pending に戻す（#604）。前からの行は NULL
    granted_draw_id = Column(Integer, nullable=True, index=True)
    attempts = Column(Integer, default=0, nullable=False, server_default="0")
    granted_at = Column(DateTime(timezone=True), nullable=True)
    created_at = Column(DateTime(timezone=True), server_default=func.now(), nullable=False)
    updated_at = Column(DateTime(timezone=True), onupdate=func.now(), nullable=True)

    gacha_set = relationship("GachaSet", lazy="raise")
    target = relationship("Target", lazy="raise")
    prize = relationship("GachaPrize", lazy="selectin")

    def __repr__(self):
        return (
            f"<DeferredPityGrant(id={self.id}, gacha_prize_id={self.gacha_prize_id}, "
            f"status={self.status})>"
        )


class GachaPityGrant(Base):
    """Pity reward waiting for the project owner to choose a prize."""

    __tablename__ = "gacha_pity_grants"
    # 一意の制約は外した（every_n・total_pt の交換は同じリスナーに何件も出来る。仮の景品も同じになる）

    id = Column(Integer, primary_key=True, index=True)
    gacha_set_id = Column(Integer, ForeignKey("gacha_sets.id"), nullable=False, index=True)
    target_id = Column(Integer, ForeignKey("targets.id"), nullable=False, index=True)
    gacha_prize_id = Column(Integer, ForeignKey("gacha_prizes.id"), nullable=False, index=True)
    # pending → granted。権利を作った引きを取り消すと voided、戻すと pending（#445）
    status = Column(String(20), default="pending", nullable=False, server_default="pending")
    # この権利を作った引き（gacha_draws.id）。前からの行は NULL。引きを消す経路が多いので外部キーにはしない
    draw_id = Column(Integer, nullable=True, index=True)
    # 選んだ景品を渡した引き（kind="pity"）。取り消すと権利を交換待ちに戻す（#573）。前からの行は NULL
    granted_draw_id = Column(Integer, nullable=True, index=True)
    granted_at = Column(DateTime(timezone=True), nullable=True)
    created_at = Column(DateTime(timezone=True), server_default=func.now(), nullable=True)

    gacha_set = relationship("GachaSet", lazy="raise")
    target = relationship("Target", lazy="raise")
    prize = relationship("GachaPrize", lazy="selectin")

    def __repr__(self):
        return (
            f"<GachaPityGrant(id={self.id}, gacha_prize_id={self.gacha_prize_id}, "
            f"status={self.status})>"
        )


from sqlalchemy import event, select as _select  # noqa: E402
from sqlalchemy.orm import object_session  # noqa: E402


@event.listens_for(GachaSet, "before_insert")
def _append_to_event(mapper, connection, target):
    """並びを指定せずに作ったガチャは、そのイベントの最後に置く（#356。作る・コピー・取り込みのどの経路も）。"""
    if target.sort_order is not None:
        return
    top = connection.execute(_select(func.max(GachaSet.sort_order)).where(GachaSet.project_id == target.project_id)).scalar()
    # 同じ flush でまとめて入る行（まだ DB に無い）は、先に番号を決めた物の後ろにする
    sess = object_session(target)
    pending = [o.sort_order for o in (sess.new if sess else ())
               if isinstance(o, GachaSet) and o is not target and o.project_id == target.project_id and o.sort_order is not None]
    target.sort_order = max([-1 if top is None else top, *pending]) + 1
