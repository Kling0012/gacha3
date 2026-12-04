"""反復型ガチャ集計に被り数を追加する場合の受け入れ例。"""

from __future__ import annotations

from datetime import datetime, timezone

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.gacha import GachaRoll
from app.services import roll_store
from app.services.gacha_engine import (
    get_all_gacha_history_for_target,
    get_target_gacha_summary,
)


def _prize_ids(gacha_set) -> dict[str, int]:
    return {prize.name: prize.id for prize in gacha_set.prizes}


async def _write_draw(
    db: AsyncSession,
    gacha_set,
    target: Target,
    prize_id: int,
    count: int,
    void: bool = False,
):
    draw = await roll_store.write_draw(
        db,
        gacha_set_id=gacha_set.id,
        target_id=target.id,
        rolls=[{"gacha_prize_id": prize_id, "roll_number": index + 1} for index in range(count)],
    )
    if void:
        draw.voided_at = datetime.now(timezone.utc)
    await db.commit()
    return draw


async def _write_legacy_rolls(
    db: AsyncSession,
    gacha_set,
    target: Target,
    prize_id: int,
    count: int,
    void: bool = False,
) -> None:
    rolls = [
        GachaRoll(
            gacha_set_id=gacha_set.id,
            target_id=target.id,
            gacha_prize_id=prize_id,
            roll_number=roll_number,
        )
        for roll_number in range(1, count + 1)
    ]
    db.add_all(rolls)
    await db.flush()
    if void:
        for roll in rolls:
            roll.voided_at = datetime.now(timezone.utc)
    await db.commit()


async def test_target_summary_counts_same_prize_as_duplicates(
    db_session: AsyncSession,
    test_gacha_set_with_prizes,
    test_target: Target,
) -> None:
    prize_ids = _prize_ids(test_gacha_set_with_prizes)

    await _write_draw(db_session, test_gacha_set_with_prizes, test_target, prize_ids["Test Prize"], 3)

    summary = await get_target_gacha_summary(db_session, test_gacha_set_with_prizes.id, test_target.id)

    assert summary["total_rolls"] == 3
    assert summary["wins"] == 3
    assert summary["distinct_prize_count"] == 1
    assert summary["duplicate_count"] == 2


async def test_target_summary_counts_legacy_single_roll_records(
    db_session: AsyncSession,
    test_gacha_set_with_prizes,
    test_target: Target,
) -> None:
    prize_ids = _prize_ids(test_gacha_set_with_prizes)

    await _write_legacy_rolls(db_session, test_gacha_set_with_prizes, test_target, prize_ids["Test Prize"], 3)

    summary = await get_target_gacha_summary(db_session, test_gacha_set_with_prizes.id, test_target.id)

    assert summary["total_rolls"] == 3
    assert summary["wins"] == 3
    assert summary["distinct_prize_count"] == 1
    assert summary["duplicate_count"] == 2


async def test_target_summary_excludes_voided_compact_draw(
    db_session: AsyncSession,
    test_gacha_set_with_prizes,
    test_target: Target,
) -> None:
    prize_ids = _prize_ids(test_gacha_set_with_prizes)

    await _write_draw(db_session, test_gacha_set_with_prizes, test_target, prize_ids["Test Prize"], 3, void=True)

    summary = await get_target_gacha_summary(db_session, test_gacha_set_with_prizes.id, test_target.id)

    assert summary["total_rolls"] == 0
    assert summary["wins"] == 0
    assert summary["loses"] == 0
    assert summary["distinct_prize_count"] == 0
    assert summary["duplicate_count"] == 0


async def test_target_summary_excludes_voided_legacy_roll(
    db_session: AsyncSession,
    test_gacha_set_with_prizes,
    test_target: Target,
) -> None:
    prize_ids = _prize_ids(test_gacha_set_with_prizes)

    await _write_legacy_rolls(db_session, test_gacha_set_with_prizes, test_target, prize_ids["Test Prize"], 3, void=True)

    summary = await get_target_gacha_summary(db_session, test_gacha_set_with_prizes.id, test_target.id)

    assert summary["total_rolls"] == 0
    assert summary["wins"] == 0
    assert summary["loses"] == 0
    assert summary["distinct_prize_count"] == 0
    assert summary["duplicate_count"] == 0


async def test_target_summary_does_not_count_losses_as_duplicates(
    db_session: AsyncSession,
    test_gacha_set_with_prizes,
    test_target: Target,
) -> None:
    prize_ids = _prize_ids(test_gacha_set_with_prizes)

    await _write_draw(db_session, test_gacha_set_with_prizes, test_target, prize_ids["Lose"], 3)

    summary = await get_target_gacha_summary(db_session, test_gacha_set_with_prizes.id, test_target.id)

    assert summary["total_rolls"] == 3
    assert summary["wins"] == 0
    assert summary["loses"] == 3
    assert summary["distinct_prize_count"] == 0
    assert summary["duplicate_count"] == 0


async def test_target_summary_with_no_records_reports_zero_duplicates(
    db_session: AsyncSession,
    test_gacha_set_with_prizes,
    test_target: Target,
) -> None:
    summary = await get_target_gacha_summary(db_session, test_gacha_set_with_prizes.id, test_target.id)

    assert summary["total_rolls"] == 0
    assert summary["wins"] == 0
    assert summary["loses"] == 0
    assert summary["distinct_prize_count"] == 0
    assert summary["duplicate_count"] == 0


async def test_per_gacha_history_summary_counts_compact_duplicates(
    db_session: AsyncSession,
    test_gacha_set_with_prizes,
    test_target: Target,
) -> None:
    prize_ids = _prize_ids(test_gacha_set_with_prizes)

    await _write_draw(db_session, test_gacha_set_with_prizes, test_target, prize_ids["Test Prize"], 3)

    rows = await get_all_gacha_history_for_target(db_session, test_target.id)

    assert len(rows) == 1
    assert rows[0]["gacha_set_id"] == test_gacha_set_with_prizes.id
    assert rows[0]["total_rolls"] == 3
    assert rows[0]["wins"] == 3
    assert rows[0]["distinct_prize_count"] == 1
    assert rows[0]["duplicate_count"] == 2


async def test_gacha_summary_api_keeps_existing_shape_while_adding_duplicates(
    client,
    db_session: AsyncSession,
    test_user_token: str,
    test_gacha_set_with_prizes,
    test_target: Target,
    test_file,
    test_project,
) -> None:
    prize_ids = _prize_ids(test_gacha_set_with_prizes)

    await _write_draw(db_session, test_gacha_set_with_prizes, test_target, prize_ids["Test Prize"], 3)

    response = await client.get(
        f"/api/projects/{test_project.id}/targets/{test_target.id}/gacha-summary",
        params={"gacha_set_id": test_gacha_set_with_prizes.id},
        headers={"Authorization": f"Bearer {test_user_token}"},
    )

    assert response.status_code == 200
    body = response.json()
    assert body["total_rolls"] == 3
    assert body["wins"] == 3
    assert body["loses"] == 0
    assert body["file_ids"] == [test_file.id]
    assert "rolls" in body
    assert "next_offset" in body
    assert body["distinct_prize_count"] == 1
    assert body["duplicate_count"] == 2
