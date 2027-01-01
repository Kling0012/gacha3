"""
PrizeTag service for managing prize tags.
"""
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select
from typing import Optional, List, Dict, Iterable
import copy
from fastapi import HTTPException, status

from app.models.prize_tag import PrizeTag


# Default tags to create for new projects
DEFAULT_TAGS = [
    {"name": "N", "color": "#9CA3AF", "sort_order": 0},
    {"name": "R", "color": "#3B82F6", "sort_order": 1},
    {"name": "SR", "color": "#A855F7", "sort_order": 2},
    {"name": "SSR", "color": "#F59E0B", "sort_order": 3},
    {"name": "UR", "color": "#EF4444", "sort_order": 4},
    {"name": "LR", "color": "#EC4899", "sort_order": 5},
]


async def get_project_tags(
    db: AsyncSession,
    project_id: int,
    gacha_set_id: Optional[int] = None,
) -> List[PrizeTag]:
    """Get tags for a project, ordered by sort_order.

    gacha_set_id を渡すとそのガチャのレアリティだけ。渡さなければイベントの全部（全部のガチャの分と、
    分ける前の残り）。id で引く古い読み手のために全部も返せるようにしておく。
    """
    q = select(PrizeTag).where(PrizeTag.project_id == project_id)
    if gacha_set_id is not None:
        q = q.where(PrizeTag.gacha_set_id == gacha_set_id)
    result = await db.execute(q.order_by(PrizeTag.sort_order, PrizeTag.id))
    return list(result.scalars().all())


def _same_scope(project_id: int, gacha_set_id: Optional[int]):
    """名前が重なってはいけない範囲: ガチャのレアリティはそのガチャの中、残りはイベントの残りの中"""
    if gacha_set_id is not None:
        return (PrizeTag.gacha_set_id == gacha_set_id,)
    return (PrizeTag.project_id == project_id, PrizeTag.gacha_set_id.is_(None))


async def template_tags_for_new_set(db: AsyncSession, project_id: int) -> List[PrizeTag]:
    """新しいガチャに最初から入れるレアリティの元。

    ガチャごとに分ける前は、新しいガチャもイベントの同じレアリティを見ていた。その見え方を保つため、
    このイベントでいちばん新しい、レアリティを持つガチャの物を写す。無ければ分ける前の残り。どちらも無ければ空。
    """
    from app.models.gacha import GachaSet
    sid = await db.scalar(
        select(PrizeTag.gacha_set_id)
        .join(GachaSet, GachaSet.id == PrizeTag.gacha_set_id)
        .where(PrizeTag.project_id == project_id, GachaSet.project_id == project_id)
        .order_by(PrizeTag.gacha_set_id.desc())
        .limit(1)
    )
    if sid is not None:
        return await get_project_tags(db, project_id, sid)
    return await legacy_project_tags(db, project_id)


async def legacy_project_tags(db: AsyncSession, project_id: int) -> List[PrizeTag]:
    """ガチャに分ける前の残り（gacha_set_id が空）"""
    result = await db.execute(
        select(PrizeTag)
        .where(PrizeTag.project_id == project_id, PrizeTag.gacha_set_id.is_(None))
        .order_by(PrizeTag.sort_order, PrizeTag.id)
    )
    return list(result.scalars().all())


async def seed_new_set_tags(db: AsyncSession, project_id: int, gacha_set_id: int) -> Dict:
    """新しいガチャのレアリティを用意する。戻り値は 元の id → このガチャの id。

    ガチャに分ける前の残りがあれば、migration と同じく最初のガチャがその行をそのまま受け持つ（id は変わらない）。
    無ければ、いちばん新しいガチャの物を写す。
    """
    from app.models.gacha import GachaSet
    has_set = await db.scalar(
        select(PrizeTag.id).join(GachaSet, GachaSet.id == PrizeTag.gacha_set_id)
        .where(PrizeTag.project_id == project_id, PrizeTag.gacha_set_id != gacha_set_id).limit(1)
    )
    legacy = await legacy_project_tags(db, project_id)
    if legacy and has_set is None:
        for t in legacy:
            t.gacha_set_id = gacha_set_id
        await db.flush()
        return {t.id: t.id for t in legacy}
    return await clone_tags_into_set(db, project_id, gacha_set_id, await template_tags_for_new_set(db, project_id))


async def clone_tags_into_set(
    db: AsyncSession,
    project_id: int,
    gacha_set_id: int,
    sources: Iterable,
) -> Dict:
    """sources（PrizeTag か name/color/probability/sort_order を持つ dict、dict なら key も）を、このガチャの
    レアリティとして写す。戻り値は 元の id（dict は key）→ 新しい id。同じ名前は 1 つにまとめる。"""
    by_name: Dict[str, PrizeTag] = {t.name: t for t in await get_project_tags(db, project_id, gacha_set_id)}
    new_tags: List[PrizeTag] = []
    key_to_tag: List[tuple] = []
    for src in sources:
        get = (lambda k: src.get(k)) if isinstance(src, dict) else (lambda k: getattr(src, k))
        key = get("key") if isinstance(src, dict) else src.id
        name = get("name")
        t = by_name.get(name)
        if t is None:
            t = PrizeTag(project_id=project_id, gacha_set_id=gacha_set_id, name=name, color=get("color"),
                         probability=get("probability"), sort_order=get("sort_order") or 0)
            by_name[name] = t
            new_tags.append(t)
        key_to_tag.append((key, t))
    if new_tags:
        db.add_all(new_tags)
        await db.flush()
    return {key: t.id for key, t in key_to_tag}


def remap_rule_tags(rules, tag_map: Dict):
    """天井の決まりの中のレアリティの参照（tag_ids と画面用の ui.tag_id）を写した先の id に直す。
    写した先の無い参照はそのまま残す（意味を変えない）。"""
    if not rules:
        return rules
    out = copy.deepcopy(rules)
    for r in out:
        if not isinstance(r, dict):
            continue
        if r.get("tag_ids"):
            r["tag_ids"] = list(dict.fromkeys(tag_map.get(x, x) for x in r["tag_ids"]))
        ui = r.get("ui")
        if isinstance(ui, dict) and ui.get("tag_id") is not None:
            ui["tag_id"] = tag_map.get(ui["tag_id"], ui["tag_id"])
    return out


async def create_tag(
    db: AsyncSession,
    project_id: int,
    name: str,
    color: Optional[str] = None,
    probability: Optional[float] = None,
    sort_order: int = 0,
    gacha_set_id: Optional[int] = None,
) -> PrizeTag:
    """Create a new prize tag (gacha_set_id があればそのガチャのレアリティ)."""
    # Check for duplicate name
    existing = await db.execute(
        select(PrizeTag).where(*_same_scope(project_id, gacha_set_id), PrizeTag.name == name)
    )
    if existing.scalar_one_or_none():
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"タグ「{name}」は既に存在します"
        )

    tag = PrizeTag(
        project_id=project_id,
        gacha_set_id=gacha_set_id,
        name=name,
        color=color,
        probability=probability,
        sort_order=sort_order
    )
    db.add(tag)
    await db.commit()
    await db.refresh(tag)
    return tag


async def _used_by_drawn_set(db: AsyncSession, tag_id: int) -> bool:
    """その等級を使う景品が、抽選済みのガチャ（取り消した引きも数える）にあるか。確率と削除を止める判定（4b）。"""
    from app.models.gacha import GachaPrize
    from app.services import roll_store
    set_ids = (await db.scalars(select(GachaPrize.gacha_set_id).where(GachaPrize.tag_id == tag_id).distinct())).all()
    return bool(await roll_store.sets_with_rolls(db, set_ids))


async def _in_drawn_set(db: AsyncSession, tag: PrizeTag) -> bool:
    """その等級のガチャ（等級がガチャごとの時）か、その等級を使う景品のガチャが抽選済みか。並びを止める判定（#614）。"""
    from app.services import roll_store
    if tag.gacha_set_id is not None and await roll_store.set_has_rolls(db, tag.gacha_set_id):
        return True
    return await _used_by_drawn_set(db, tag.id)


async def update_tag(
    db: AsyncSession,
    tag_id: int,
    project_id: int,
    name: Optional[str] = None,
    color: Optional[str] = None,
    probability: Optional[float] = None,
    sort_order: Optional[int] = None
) -> PrizeTag:
    """Update a prize tag."""
    result = await db.execute(
        select(PrizeTag).where(
            PrizeTag.id == tag_id,
            PrizeTag.project_id == project_id
        )
    )
    tag = result.scalar_one_or_none()
    if not tag:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="タグが見つかりません"
        )

    if name is not None and name != tag.name:
        # Check for duplicate name
        dup = await db.execute(
            select(PrizeTag).where(
                *_same_scope(project_id, tag.gacha_set_id),
                PrizeTag.name == name,
                PrizeTag.id != tag_id
            )
        )
        if dup.scalar_one_or_none():
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"タグ「{name}」は既に存在します"
            )
        tag.name = name

    if color is not None:
        tag.color = color
    if probability is not None:
        if (tag.probability is None or float(tag.probability) != probability) and await _used_by_drawn_set(db, tag.id):
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST,
                                detail="既にガチャ実行履歴があるため、この等級の確率は変更できません。複製して調整してください")
        tag.probability = probability
    if sort_order is not None:
        # 天井の「〜以上」は保存した時のレアリティの一覧で数えるので、引いた後は並びを変えない（#614）
        if sort_order != tag.sort_order and await _in_drawn_set(db, tag):
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST,
                                detail="既にガチャ実行履歴があるため、レアリティの並びは変更できません。複製して調整してください")
        tag.sort_order = sort_order

    await db.commit()
    await db.refresh(tag)
    return tag


async def delete_tag(
    db: AsyncSession,
    tag_id: int,
    project_id: int
) -> bool:
    """Delete a prize tag. Removes tag assignment from prizes (sets tag_id to NULL)."""
    result = await db.execute(
        select(PrizeTag).where(
            PrizeTag.id == tag_id,
            PrizeTag.project_id == project_id
        )
    )
    tag = result.scalar_one_or_none()
    if not tag:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="タグが見つかりません"
        )

    if await _used_by_drawn_set(db, tag.id):
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST,
                            detail="既にガチャ実行履歴があるため、この等級は削除できません。複製して調整してください")

    # Nullify tag_id on prizes
    from app.models.gacha import GachaPrize
    prizes_result = await db.execute(
        select(GachaPrize).where(GachaPrize.tag_id == tag_id)
    )
    for prize in prizes_result.scalars().all():
        prize.tag_id = None

    await db.delete(tag)
    await db.commit()
    return True


async def ensure_default_tags(
    db: AsyncSession,
    project_id: int
) -> List[PrizeTag]:
    """Ensure default tags exist for a project. Called on project creation."""
    existing = await get_project_tags(db, project_id)
    if existing:
        return existing

    tags = []
    for tag_data in DEFAULT_TAGS:
        tag = PrizeTag(
            project_id=project_id,
            **tag_data
        )
        db.add(tag)
        tags.append(tag)

    await db.commit()
    for tag in tags:
        await db.refresh(tag)
    return tags


async def tag_for_set(db: AsyncSession, project_id: int, gacha_set_id: int, tag_id: Optional[int]) -> Optional[int]:
    """景品に付けるレアリティを、このガチャの物に合わせる。

    ほかのガチャのレアリティや分ける前の残りを指されたら（古い画面から送られた時など）、同じ名前の
    このガチャのレアリティを使い、無ければ同じ色・並び・確率で作る。ほかのガチャのレアリティは変えない。
    """
    if tag_id is None:
        return None
    tag = await db.get(PrizeTag, tag_id)
    if tag is not None and tag.gacha_set_id == gacha_set_id:
        return tag_id
    # 無いレアリティ・ほかのイベント（ほかのアカウントを含む）のレアリティは付けない（#441）
    if tag is None or tag.project_id != project_id:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="レアリティが見つかりません")
    return (await clone_tags_into_set(db, project_id, gacha_set_id, [tag]))[tag.id]


async def rules_for_set(db: AsyncSession, project_id: int, gacha_set_id: int, rules):
    """天井の決まりの中のレアリティを、このガチャの物に合わせる（古い画面から別のガチャの id が来た時のため）"""
    if not rules:
        return rules
    ids = {x for r in rules if isinstance(r, dict) for x in (r.get("tag_ids") or [])}
    ids |= {r["ui"]["tag_id"] for r in rules if isinstance(r, dict) and isinstance(r.get("ui"), dict) and r["ui"].get("tag_id") is not None}
    m = {}
    for tid in ids:
        if await db.get(PrizeTag, tid) is None:
            continue  # 消したレアリティを指す古い決まりは今まで通りそのまま残す（引く時に使われない）
        new = await tag_for_set(db, project_id, gacha_set_id, tid)
        if new != tid:
            m[tid] = new
    return remap_rule_tags(rules, m) if m else rules
