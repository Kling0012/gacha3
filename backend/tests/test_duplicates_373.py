"""被り（当たりの合計 − もらった景品の種類）の集計（#373）。数えるのは roll_store.lines() を通す。"""
from datetime import datetime, timezone

import pytest

from app.models.gacha import DrawMode, GachaPrize, GachaRoll, GachaSet, GachaSetStatus
from app.services import roll_store
from app.services.gacha_engine import get_all_gacha_history_for_target, get_target_gacha_summary


async def _set(db, project, name="被り"):
    gs = GachaSet(project_id=project.id, name=name, draw_mode=DrawMode.REPEATABLE.value, status=GachaSetStatus.ACTIVE.value)
    db.add(gs)
    await db.flush()
    return gs


async def _prize(db, gs, name, is_lose=False):
    p = GachaPrize(gacha_set_id=gs.id, file_id=None, name=name, weight=1, is_lose=is_lose)
    db.add(p)
    await db.flush()
    return p


async def _draw(db, gs, target, prizes, at=None):
    """新しい形（gacha_draws + items）で 1 回の引きを書く。"""
    rolls = [{"gacha_prize_id": p.id, "roll_number": i + 1} for i, p in enumerate(prizes)]
    return await roll_store.write_draw(db, gacha_set_id=gs.id, target_id=target.id, rolls=rolls, created_at=at)


async def _old_rolls(db, gs, target, prizes):
    """古い形（gacha_rolls に 1 連 1 行）を直に作る。"""
    for i, p in enumerate(prizes):
        db.add(GachaRoll(gacha_set_id=gs.id, target_id=target.id, gacha_prize_id=p.id, roll_number=i + 1,
                         rolled_at=datetime.now(timezone.utc)))
    await db.flush()


async def test_same_prize_three_times_is_two_duplicates(db_session, test_project, test_target):
    gs = await _set(db_session, test_project)
    a = await _prize(db_session, gs, "A")
    await _draw(db_session, gs, test_target, [a, a, a])
    await db_session.commit()

    s = await get_target_gacha_summary(db_session, gs.id, test_target.id)
    assert (s["wins"], s["distinct_prizes"], s["duplicates"]) == (3, 1, 2)


async def test_old_form_rolls_count_the_same_way(db_session, test_project, test_target):
    gs = await _set(db_session, test_project)
    a = await _prize(db_session, gs, "A")
    b = await _prize(db_session, gs, "B")
    await _old_rolls(db_session, gs, test_target, [a, a, a, b])
    await db_session.commit()

    s = await get_target_gacha_summary(db_session, gs.id, test_target.id)
    assert (s["wins"], s["distinct_prizes"], s["duplicates"]) == (4, 2, 2)


async def test_voided_draw_is_not_counted(db_session, test_project, test_target):
    gs = await _set(db_session, test_project)
    a = await _prize(db_session, gs, "A")
    b = await _prize(db_session, gs, "B")
    await _draw(db_session, gs, test_target, [a, a])
    voided = await _draw(db_session, gs, test_target, [a, a, b])
    voided.voided_at = datetime.now(timezone.utc)
    await db_session.commit()

    s = await get_target_gacha_summary(db_session, gs.id, test_target.id)
    assert (s["wins"], s["distinct_prizes"], s["duplicates"]) == (2, 1, 1)


async def test_lose_prize_is_not_a_duplicate(db_session, test_project, test_target):
    gs = await _set(db_session, test_project)
    a = await _prize(db_session, gs, "A")
    lose = await _prize(db_session, gs, "ハズレ", is_lose=True)
    await _draw(db_session, gs, test_target, [a, lose, lose, lose])
    await db_session.commit()

    s = await get_target_gacha_summary(db_session, gs.id, test_target.id)
    assert (s["wins"], s["loses"], s["distinct_prizes"], s["duplicates"]) == (1, 3, 1, 0)


async def test_empty_summary_has_zero_duplicates(db_session, test_project, test_target):
    gs = await _set(db_session, test_project)
    s = await get_target_gacha_summary(db_session, gs.id, test_target.id)
    assert (s["distinct_prizes"], s["duplicates"]) == (0, 0)


async def test_history_per_set_has_distinct_and_duplicates(db_session, test_project, test_target):
    gs1 = await _set(db_session, test_project, "一つ目")
    gs2 = await _set(db_session, test_project, "二つ目")
    a1, b1 = await _prize(db_session, gs1, "A"), await _prize(db_session, gs1, "B")
    lose2 = await _prize(db_session, gs2, "ハズレ", is_lose=True)
    await _draw(db_session, gs1, test_target, [a1, a1, b1])
    await _draw(db_session, gs2, test_target, [lose2, lose2])
    await db_session.commit()

    by_set = {h["gacha_set_id"]: h for h in await get_all_gacha_history_for_target(db_session, test_target.id)}
    assert (by_set[gs1.id]["wins"], by_set[gs1.id]["distinct_prizes"], by_set[gs1.id]["duplicates"]) == (3, 2, 1)
    assert (by_set[gs2.id]["distinct_prizes"], by_set[gs2.id]["duplicates"]) == (0, 0)


async def test_set_list_duplicate_count_sums_per_listener(client, db_session, test_user_token, test_project, test_target, test_target2):
    gs = await _set(db_session, test_project, "引いた")
    idle = await _set(db_session, test_project, "引いてない")
    a, b = await _prize(db_session, gs, "A"), await _prize(db_session, gs, "B")
    lose = await _prize(db_session, gs, "ハズレ", is_lose=True)
    await _draw(db_session, gs, test_target, [a, a, a, lose])  # 3 − 1 = 2
    await _draw(db_session, gs, test_target2, [a, a, b, lose, lose])  # 3 − 2 = 1
    await db_session.commit()

    r = await client.get(f"/api/projects/{test_project.id}/gacha-sets", headers={"Authorization": f"Bearer {test_user_token}"})
    assert r.status_code == 200
    counts = {i["id"]: i["duplicate_count"] for i in r.json()["items"]}
    assert counts[gs.id] == 3
    assert counts[idle.id] == 0
