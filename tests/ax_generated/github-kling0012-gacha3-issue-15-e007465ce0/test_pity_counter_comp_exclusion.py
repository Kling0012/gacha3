"""天井カウントからコンプリートイベント（kind='comp'）の抽選を除外する。

対象の入口:
- `app.services.gacha_engine.roll_gacha`
- `app.models.gacha.GachaDraw.kind`
"""
import pytest
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.gacha import GachaDraw, GachaRoll, GachaSetStatus, DrawMode
from app.models.project import Project
from app.models.target import Target
from app.services.gacha_engine import (
    add_gacha_prize,
    create_gacha_set,
    roll_gacha,
    update_gacha_set_status,
)


_UNSET = object()
PITY_COUNT = 3


async def _create_pity_set(db_session: AsyncSession, project: Project, *, pity_counts_free: bool = False):
    """天井 3 回・通常の繰り返しガチャを作り、景品を 1 つだけ置く。"""
    gacha_set = await create_gacha_set(
        db=db_session,
        project_id=project.id,
        name="Pity Counter Set",
        draw_mode=DrawMode.REPEATABLE.value,
        pity_enabled=True,
        pity_count=PITY_COUNT,
        pity_counts_free=pity_counts_free,
    )
    prize = await add_gacha_prize(
        db_session,
        gacha_set.id,
        "Lose",
        1,
        is_lose=True,
    )
    await update_gacha_set_status(
        db_session, gacha_set.id, GachaSetStatus.ACTIVE.value
    )
    return gacha_set, prize


async def _seed_draw_rolls(
    db_session: AsyncSession,
    gacha_set,
    target: Target,
    prize,
    *,
    roll_count: int = 2,
    kind=_UNSET,
    is_free_draw: bool = False,
):
    """1 つの抽選（GachaDraw）に複数の抽選履歴を持たせる。"""
    draw = GachaDraw(gacha_set_id=gacha_set.id, target_id=target.id)
    if kind is not _UNSET:
        draw.kind = kind
    db_session.add(draw)
    await db_session.flush()

    for index in range(roll_count):
        db_session.add(
            GachaRoll(
                gacha_set_id=gacha_set.id,
                target_id=target.id,
                gacha_prize_id=prize.id,
                roll_number=index + 1,
                is_pity=False,
                is_free_draw=is_free_draw,
                draw_id=draw.id,
            )
        )
    await db_session.commit()
    return draw


async def _seed_legacy_rolls(
    db_session: AsyncSession,
    gacha_set,
    target: Target,
    prize,
    *,
    roll_count: int = 2,
):
    """draw_id を持たない既存形式の抽選履歴を作る。"""
    for index in range(roll_count):
        db_session.add(
            GachaRoll(
                gacha_set_id=gacha_set.id,
                target_id=target.id,
                gacha_prize_id=prize.id,
                roll_number=index + 1,
                is_pity=False,
                is_free_draw=False,
                draw_id=None,
            )
        )
    await db_session.commit()


@pytest.mark.asyncio
async def test_pity_counter_excludes_completed_collection_draws(
    db_session: AsyncSession,
    test_project: Project,
    test_target: Target,
):
    """コンプリート抽選の 2 回は天井カウントに入らず、次の 1 回では天井にならない。"""
    gacha_set, prize = await _create_pity_set(db_session, test_project)
    await _seed_draw_rolls(
        db_session, gacha_set, test_target, prize, kind="comp"
    )

    result = await roll_gacha(
        db=db_session,
        gacha_set_id=gacha_set.id,
        target_id=test_target.id,
        count=1,
    )

    assert result["is_pity"] is False


@pytest.mark.asyncio
async def test_pity_counter_counts_normal_draws(
    db_session: AsyncSession,
    test_project: Project,
    test_target: Target,
):
    """通常抽選の 2 回は従来どおり天井カウントに含まれる。"""
    gacha_set, prize = await _create_pity_set(db_session, test_project)
    await _seed_draw_rolls(
        db_session, gacha_set, test_target, prize, kind="normal"
    )

    result = await roll_gacha(
        db=db_session,
        gacha_set_id=gacha_set.id,
        target_id=test_target.id,
        count=1,
    )

    assert result["is_pity"] is True


@pytest.mark.asyncio
async def test_pity_counter_counts_distribution_free_draws(
    db_session: AsyncSession,
    test_project: Project,
    test_target: Target,
):
    """「無料の回も含める」ガチャでは、ビラ配布後の無料抽選も天井カウントに含まれる。"""
    gacha_set, prize = await _create_pity_set(db_session, test_project, pity_counts_free=True)
    await _seed_draw_rolls(
        db_session,
        gacha_set,
        test_target,
        prize,
        kind="normal",
        is_free_draw=True,
    )

    result = await roll_gacha(
        db=db_session,
        gacha_set_id=gacha_set.id,
        target_id=test_target.id,
        count=1,
    )

    assert result["is_pity"] is True


@pytest.mark.asyncio
async def test_pity_counter_counts_legacy_rolls_without_draw(
    db_session: AsyncSession,
    test_project: Project,
    test_target: Target,
):
    """既存の draw_id なし抽選履歴は、引き続き天井カウントに含まれる。"""
    gacha_set, prize = await _create_pity_set(db_session, test_project)
    await _seed_legacy_rolls(db_session, gacha_set, test_target, prize)

    result = await roll_gacha(
        db=db_session,
        gacha_set_id=gacha_set.id,
        target_id=test_target.id,
        count=1,
    )

    assert result["is_pity"] is True


@pytest.mark.asyncio
async def test_pity_counter_excludes_comp_but_counts_normal_draws(
    db_session: AsyncSession,
    test_project: Project,
    test_target: Target,
):
    """コンプ 1 回は除外し、通常 1 回は数えるため、合計 2 回では天井にならない。"""
    gacha_set, prize = await _create_pity_set(db_session, test_project)
    await _seed_draw_rolls(
        db_session, gacha_set, test_target, prize, roll_count=1, kind="comp"
    )
    await _seed_draw_rolls(
        db_session, gacha_set, test_target, prize, roll_count=1, kind="normal"
    )

    result = await roll_gacha(
        db=db_session,
        gacha_set_id=gacha_set.id,
        target_id=test_target.id,
        count=1,
    )

    assert result["is_pity"] is False


@pytest.mark.asyncio
async def test_pity_counter_excludes_comp_but_counts_free_draws(
    db_session: AsyncSession,
    test_project: Project,
    test_target: Target,
):
    """「無料の回も含める」ガチャでは、コンプ 1 回は除外し、無料抽選 1 回は数えるため、合計 2 回では天井にならない。"""
    gacha_set, prize = await _create_pity_set(db_session, test_project, pity_counts_free=True)
    await _seed_draw_rolls(
        db_session, gacha_set, test_target, prize, roll_count=1, kind="comp"
    )
    await _seed_draw_rolls(
        db_session,
        gacha_set,
        test_target,
        prize,
        roll_count=1,
        kind="normal",
        is_free_draw=True,
    )

    result = await roll_gacha(
        db=db_session,
        gacha_set_id=gacha_set.id,
        target_id=test_target.id,
        count=1,
    )

    assert result["is_pity"] is False
