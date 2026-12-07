"""
Probability calculation and validation service for gacha sets.
Supports Weight mode and Fixed probability mode.
"""
from decimal import Decimal
from typing import List, Dict, Optional, Tuple
from collections import defaultdict
from fastapi import HTTPException, status

from app.models.gacha import GachaSet, GachaPrize, ProbabilityMode
from app.models.prize_tag import PrizeTag


PICKUP_RATES = (150, 200, 300, 500)  # ピックアップの倍率（百分率、#381）


def pickup_factor(gacha_set: GachaSet, prize: GachaPrize) -> Decimal:
    """f_i: ピックアップの景品は倍率、他は 1。ハズレは付けられないが、付いていても 1 として扱う。"""
    if getattr(prize, "is_pickup", False) and not prize.is_lose:
        return Decimal(gacha_set.pickup_rate or 200) / Decimal(100)
    return Decimal(1)


def pickup_weights(gacha_set: GachaSet, prizes: List[GachaPrize]) -> Dict[int, Decimal]:
    """重みモードのピックアップ（#381）。等級（tag_id、等級なしは 1 つの組）ごとに
    e_i = w_i·f_i·W_g / Σ w_j·f_j で配り直す。組の合計の重みは変わらない。
    組の全部がピックアップ・どれも違う・W_g=0 なら w_i のまま（今とまったく同じ値）。prizes は今引ける景品だけを渡す。
    ハズレは等級なしの当たりとは別の組に分ける。"""
    groups: Dict[Tuple[bool, Optional[int]], List[GachaPrize]] = defaultdict(list)
    for p in prizes:
        groups[(bool(p.is_lose), p.tag_id)].append(p)
    out: Dict[int, Decimal] = {}
    for g in groups.values():
        f = {p.id: pickup_factor(gacha_set, p) for p in g}
        w_g = sum(Decimal(p.weight or 0) for p in g)
        if w_g <= 0 or len(set(f.values())) == 1:
            out.update({p.id: Decimal(p.weight or 0) for p in g})
            continue
        s = sum(Decimal(p.weight or 0) * f[p.id] for p in g)
        out.update({p.id: Decimal(p.weight or 0) * f[p.id] * w_g / s for p in g})
    return out


def fixed_shares(gacha_set: GachaSet, tag_prizes: List[GachaPrize], tag_probability: Decimal) -> Dict[int, Decimal]:
    """固定確率モード: 等級の確率 P_t を P_t·f_i/Σf_j で分ける（ピックアップが無ければ等分と同じ値）。"""
    f = {p.id: pickup_factor(gacha_set, p) for p in tag_prizes}
    if len(set(f.values())) == 1:
        per = tag_probability / len(tag_prizes)
        return {p.id: per for p in tag_prizes}
    total = sum(f.values())
    return {p.id: tag_probability * f[p.id] / total for p in tag_prizes}


class ProbabilityValidationResult:
    """Result of probability validation."""
    
    def __init__(self):
        self.is_valid: bool = True
        self.errors: List[str] = []
        self.warnings: List[str] = []
        self.prize_probabilities: Dict[int, Decimal] = {}  # prize_id -> calculated probability (%)
        self.tag_probabilities: Dict[int, Decimal] = {}  # tag_id -> calculated total probability (%)
        self.total_probability: Decimal = Decimal("0")
    
    def add_error(self, message: str):
        """Add an error and mark validation as failed."""
        self.errors.append(message)
        self.is_valid = False
    
    def add_warning(self, message: str):
        """Add a warning (doesn't fail validation)."""
        self.warnings.append(message)
    
    def to_dict(self) -> dict:
        """Convert to dictionary for API response."""
        return {
            "is_valid": self.is_valid,
            "errors": self.errors,
            "warnings": self.warnings,
            "prize_probabilities": {str(k): float(v) for k, v in self.prize_probabilities.items()},
            "tag_probabilities": {str(k): float(v) for k, v in self.tag_probabilities.items()},
            "total_probability": float(self.total_probability),
        }


def validate_fixed_probability_mode(
    gacha_set: GachaSet,
    prizes: List[GachaPrize],
    tags: Dict[int, PrizeTag],
    pickup: bool = True,
) -> ProbabilityValidationResult:
    """
    Validate fixed probability mode configuration.

    Requirements:
    - All prizes must have exactly one tag
    - All used tags must have probability set
    - Total probability must equal 100%
    """
    result = ProbabilityValidationResult()

    if not prizes:
        result.add_error("景品が登録されていません")
        return result

    # Check: All prizes must have tags
    prizes_without_tag = [p for p in prizes if p.tag_id is None]
    if prizes_without_tag:
        prize_names = ", ".join([p.name for p in prizes_without_tag[:3]])
        if len(prizes_without_tag) > 3:
            prize_names += f" ...他{len(prizes_without_tag) - 3}件"
        result.add_error(f"タグ未設定の賞品があります: {prize_names}")

    # Group prizes by tag
    prizes_by_tag: Dict[int, List[GachaPrize]] = defaultdict(list)
    for prize in prizes:
        if prize.tag_id:
            prizes_by_tag[prize.tag_id].append(prize)

    # Check: All used tags must have probability set
    for tag_id in prizes_by_tag.keys():
        tag = tags.get(tag_id)
        if not tag:
            result.add_error(f"タグID {tag_id} が見つかりません")
            continue
        if tag.probability is None:
            result.add_error(f"タグ「{tag.name}」に確率が設定されていません")

    # Calculate probabilities: distribute tag probability equally among prizes in that tag
    total_probability = Decimal("0")

    for tag_id, tag_prizes in prizes_by_tag.items():
        tag = tags.get(tag_id)
        if not tag or tag.probability is None:
            continue

        tag_probability = Decimal(str(tag.probability))
        result.tag_probabilities[tag_id] = tag_probability

        shares = fixed_shares(gacha_set, tag_prizes, tag_probability) if pickup else {p.id: tag_probability / len(tag_prizes) for p in tag_prizes}
        for prize_id, share in shares.items():
            result.prize_probabilities[prize_id] = share
            total_probability += share

    result.total_probability = total_probability

    # Check: Total probability must be exactly 100%
    if abs(total_probability - Decimal("100")) > Decimal("0.01"):
        if total_probability > Decimal("100"):
            result.add_error(
                f"全タグの確率合計が100%を超えています（現在: {float(total_probability):.2f}%）"
            )
        else:
            result.add_error(
                f"全タグの確率合計が100%未満です（現在: {float(total_probability):.2f}%）"
            )

    return result


def validate_weight_mode(
    gacha_set: GachaSet,
    prizes: List[GachaPrize]
) -> ProbabilityValidationResult:
    """
    Validate weight mode configuration.
    
    Requirements:
    - Weights must be >= 0 (0 = never in the normal draw, only by pity), and at least one > 0
    - At least one prize must exist
    """
    result = ProbabilityValidationResult()
    
    if not prizes:
        result.add_error("景品が登録されていません")
        return result
    
    total_weight = 0
    for prize in prizes:
        if prize.weight < 0:
            result.add_error(f"賞品「{prize.name}」の重みが0未満です")
            continue
        total_weight += prize.weight
    
    if total_weight == 0:
        result.add_error("有効な重みを持つ賞品がありません")
        return result
    
    # Calculate probabilities as percentages
    eff = pickup_weights(gacha_set, prizes)
    for prize in prizes:
        if prize.weight >= 1:
            prob = eff[prize.id] / Decimal(str(total_weight)) * Decimal("100")
            result.prize_probabilities[prize.id] = prob
    
    result.total_probability = Decimal("100")
    result.is_valid = len(result.errors) == 0
    
    return result


def validate_gacha_set_probability(
    gacha_set: GachaSet,
    prizes: List[GachaPrize],
    tags: Dict[int, PrizeTag]
) -> ProbabilityValidationResult:
    """
    Validate gacha set probability configuration based on mode.
    """
    if gacha_set.is_fixed_probability:
        return validate_fixed_probability_mode(gacha_set, prizes, tags)
    else:
        return validate_weight_mode(gacha_set, prizes)


def calculate_prize_probabilities(
    gacha_set: GachaSet,
    prizes: List[GachaPrize],
    tags: Dict[int, PrizeTag],
    available_prize_ids: Optional[List[int]] = None,
    pickup: bool = True,
) -> Dict[int, Decimal]:
    """
    Calculate actual probabilities for each prize.
    
    For Weight mode: proportion of available prizes' weights
    For Fixed mode: use the validation result (fixed probabilities)
    
    Args:
        gacha_set: The gacha set
        prizes: All prizes in the set
        tags: Tags dictionary (tag_id -> PrizeTag)
        available_prize_ids: If provided, only these prizes are considered available
                            (for exhaustible mode)
        pickup: False なら倍率を掛けない元の値（固定確率から重みに写す所。写した後もピックアップは残すので二重に掛けない）
    
    Returns:
        Dictionary mapping prize_id to probability (0.0 to 1.0)
    """
    if available_prize_ids is not None:
        prizes = [p for p in prizes if p.id in available_prize_ids]
    
    if not prizes:
        return {}
    
    probabilities: Dict[int, Decimal] = {}
    
    if gacha_set.is_fixed_probability:
        # Fixed mode: use calculated probabilities
        result = validate_fixed_probability_mode(gacha_set, prizes, tags, pickup=pickup)
        
        # Convert from percentage (0-100) to proportion (0-1)
        for prize_id, prob in result.prize_probabilities.items():
            probabilities[prize_id] = prob / Decimal("100")
        
        # Normalize if needed (for exhaustible mode where some prizes are removed)
        total = sum(probabilities.values())
        if total > 0 and total != Decimal("1"):
            for prize_id in probabilities:
                probabilities[prize_id] = probabilities[prize_id] / total
    else:
        # Weight mode: calculate based on weights（ピックアップは今引ける景品の中の等級ごとに配り直す、#381）
        total_weight = sum(p.weight for p in prizes)
        
        if total_weight == 0:
            return {}
        
        eff = pickup_weights(gacha_set, prizes) if pickup else {p.id: Decimal(p.weight) for p in prizes}
        for prize in prizes:
            probabilities[prize.id] = eff[prize.id] / Decimal(str(total_weight))
    
    return probabilities


def weighted_random_select(
    prizes: List[GachaPrize],
    probabilities: Dict[int, Decimal]
) -> GachaPrize:
    """
    Select a prize based on probabilities using weighted random.
    
    Args:
        prizes: List of available prizes
        probabilities: Dictionary mapping prize_id to probability (0.0 to 1.0)
    
    Returns:
        Selected prize
    """
    import random
    
    if not prizes:
        raise ValueError("No prizes to select from")
    
    # Build cumulative probability list
    roll_value = Decimal(str(random.random()))
    cumulative = Decimal("0")
    
    for prize in prizes:
        prob = probabilities.get(prize.id, Decimal("0"))
        cumulative += prob
        if roll_value < cumulative:
            return prize
    
    # Fallback to last prize (shouldn't happen with valid probabilities)
    return prizes[-1]


def weighted_random_select_many(
    prizes: List[GachaPrize],
    probabilities: Dict[int, Decimal],
    k: int,
) -> List[GachaPrize]:
    """weighted_random_select を k 回したのと同じ分布で、まとめて k 個選ぶ（2026-11-22 軽量化）。
    累積の確率は weighted_random_select と同じく prizes の並び順で足す。確率の合計が 1 に満たない分は、
    weighted_random_select と同じく最後の景品に落ちる。"""
    import random
    from bisect import bisect_right

    if not prizes:
        raise ValueError("No prizes to select from")
    if k <= 0:
        return []
    cum = []
    c = Decimal("0")
    for prize in prizes:
        c += probabilities.get(prize.id, Decimal("0"))
        cum.append(float(c))
    last = len(prizes) - 1
    rnd = random.random
    return [prizes[min(bisect_right(cum, rnd()), last)] for _ in range(k)]
