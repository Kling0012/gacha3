"""
Tests for advanced gacha features:
- exhaustible_target mode (per-target exhaustible)
- fixed probability mode with tag probability
- pity (天井) system
"""
import pytest
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select

from app.models.gacha import GachaSet, GachaPrize, GachaRoll, GachaSetStatus, DrawMode, ProbabilityMode
from app.models.target import Target
from app.models.file import File
from app.models.project import Project
from app.models.prize_tag import PrizeTag
from app.services.gacha_engine import (
    create_gacha_set,
    add_gacha_prize,
    roll_gacha,
    update_gacha_set_status,
)


# ============== exhaustible_target Mode Tests ==============

@pytest.mark.asyncio
async def test_roll_gacha_exhaustible_target_no_duplicates_per_target(
    db_session: AsyncSession,
    test_project: Project,
    test_target: Target
):
    """Test that exhaustible_target prevents the same target from getting the same prize twice."""
    gacha_set = await create_gacha_set(
        db=db_session,
        project_id=test_project.id,
        name="Target Exhaustible",
        draw_mode=DrawMode.EXHAUSTIBLE_TARGET.value
    )

    # Add two prizes
    file1 = File(
        project_id=test_project.id, filename="p1.pdf", original_name="p1.pdf",
        file_path="/tmp/p1.pdf", file_size=1024, uploaded_by=1
    )
    file2 = File(
        project_id=test_project.id, filename="p2.pdf", original_name="p2.pdf",
        file_path="/tmp/p2.pdf", file_size=1024, uploaded_by=1
    )
    db_session.add_all([file1, file2])
    await db_session.flush()

    await add_gacha_prize(db_session, gacha_set.id, "Prize1", 100, file_id=file1.id)
    await add_gacha_prize(db_session, gacha_set.id, "Prize2", 100, file_id=file2.id)
    await update_gacha_set_status(db_session, gacha_set.id, GachaSetStatus.ACTIVE.value)

    # Roll multiple times for the same target
    result1 = await roll_gacha(
        db=db_session, gacha_set_id=gacha_set.id, target_id=test_target.id, count=1
    )
    result2 = await roll_gacha(
        db=db_session, gacha_set_id=gacha_set.id, target_id=test_target.id, count=1
    )

    assert result1["total_rolls"] == 1
    assert result2["total_rolls"] == 1

    # Each prize should appear at most once
    won_prize_ids = [r["prize_id"] for r in result1["results"]] + [r["prize_id"] for r in result2["results"]]
    assert len(won_prize_ids) == len(set(won_prize_ids))


@pytest.mark.asyncio
async def test_roll_gacha_exhaustible_target_exhausted(
    db_session: AsyncSession,
    test_project: Project,
    test_target: Target
):
    """Test exhaustible_target reports exhausted when all prizes are won by this target."""
    gacha_set = await create_gacha_set(
        db=db_session,
        project_id=test_project.id,
        name="Exhaustion Test",
        draw_mode=DrawMode.EXHAUSTIBLE_TARGET.value
    )

    file1 = File(
        project_id=test_project.id, filename="x1.pdf", original_name="x1.pdf",
        file_path="/tmp/x1.pdf", file_size=1024, uploaded_by=1
    )
    db_session.add(file1)
    await db_session.flush()

    await add_gacha_prize(db_session, gacha_set.id, "OnlyPrize", 100, file_id=file1.id)
    await update_gacha_set_status(db_session, gacha_set.id, GachaSetStatus.ACTIVE.value)

    # First roll wins the prize
    await roll_gacha(db_session, gacha_set.id, test_target.id, count=1)

    # Request 0 rolls; should return exhausted state since all prizes are won
    result = await roll_gacha(
        db=db_session, gacha_set_id=gacha_set.id, target_id=test_target.id, count=0
    )

    assert result["exhausted"] is True
    assert result["total_rolls"] == 0
    assert result["remaining_rolls"] == 0


@pytest.mark.asyncio
async def test_roll_gacha_exhaustible_target_independent_per_target(
    db_session: AsyncSession,
    test_project: Project,
    test_target: Target,
    test_target2: Target
):
    """Test that exhaustible_target state is per-target, not shared across targets."""
    gacha_set = await create_gacha_set(
        db=db_session,
        project_id=test_project.id,
        name="Independent Targets",
        draw_mode=DrawMode.EXHAUSTIBLE_TARGET.value
    )

    file1 = File(
        project_id=test_project.id, filename="i1.pdf", original_name="i1.pdf",
        file_path="/tmp/i1.pdf", file_size=1024, uploaded_by=1
    )
    db_session.add(file1)
    await db_session.flush()

    await add_gacha_prize(db_session, gacha_set.id, "SharedPrize", 100, file_id=file1.id)
    await update_gacha_set_status(db_session, gacha_set.id, GachaSetStatus.ACTIVE.value)

    # target1 wins the prize
    result1 = await roll_gacha(
        db=db_session, gacha_set_id=gacha_set.id, target_id=test_target.id, count=1
    )

    # target2 should still be able to win the same prize
    result2 = await roll_gacha(
        db=db_session, gacha_set_id=gacha_set.id, target_id=test_target2.id, count=1
    )

    assert result1["total_rolls"] == 1
    assert result2["total_rolls"] == 1
    # Both targets got the prize
    assert result1["results"][0]["prize_id"] == result2["results"][0]["prize_id"]


# ============== Fixed Probability Mode Tests ==============

@pytest.mark.asyncio
async def test_create_gacha_set_fixed_probability(
    db_session: AsyncSession,
    test_project: Project
):
    """Test creating a gacha set with fixed probability mode."""
    gacha_set = await create_gacha_set(
        db=db_session,
        project_id=test_project.id,
        name="Fixed Probability Set",
        probability_mode=ProbabilityMode.FIXED.value
    )

    assert gacha_set.probability_mode == ProbabilityMode.FIXED.value
    assert gacha_set.is_fixed_probability is True


@pytest.mark.asyncio
async def test_activate_gacha_set_fixed_probability_validates_total(
    db_session: AsyncSession,
    test_project: Project
):
    """Test that fixed probability mode validates total tag probability equals 100%."""
    from app.services.prize_tag import create_tag
    from fastapi import HTTPException

    gacha_set = await create_gacha_set(
        db=db_session,
        project_id=test_project.id,
        name="Invalid Fixed Prob",
        probability_mode=ProbabilityMode.FIXED.value
    )

    # Create tags with probabilities summing to 50% (invalid)
    tag_a = await create_tag(
        db=db_session, project_id=test_project.id, name="R", color="#0000FF", probability=30
    )
    tag_b = await create_tag(
        db=db_session, project_id=test_project.id, name="SR", color="#FF0000", probability=20
    )

    file1 = File(
        project_id=test_project.id, filename="r.pdf", original_name="r.pdf",
        file_path="/tmp/r.pdf", file_size=1024, uploaded_by=1
    )
    db_session.add(file1)
    await db_session.flush()

    await add_gacha_prize(
        db=db_session, gacha_set_id=gacha_set.id,
        name="R Prize", weight=1, file_id=file1.id, tag_id=tag_a.id
    )

    # Refresh gacha_set to load the new prize with its tag
    await db_session.refresh(gacha_set)

    # Activation should fail because total != 100%
    with pytest.raises(HTTPException) as exc_info:
        await update_gacha_set_status(
            db=db_session, gacha_set_id=gacha_set.id, new_status=GachaSetStatus.ACTIVE.value
        )
    assert exc_info.value.status_code == 400
    assert "固定確率" in exc_info.value.detail or "100" in exc_info.value.detail


@pytest.mark.asyncio
async def test_activate_gacha_set_fixed_probability_valid_100_percent(
    db_session: AsyncSession,
    test_project: Project
):
    """Test that fixed probability mode activates successfully when total = 100%."""
    from app.services.prize_tag import create_tag

    gacha_set = await create_gacha_set(
        db=db_session,
        project_id=test_project.id,
        name="Valid Fixed Prob",
        probability_mode=ProbabilityMode.FIXED.value
    )

    # Create tags with probabilities summing to 100%
    tag_a = await create_tag(
        db=db_session, project_id=test_project.id, name="R", color="#0000FF", probability=70
    )
    tag_b = await create_tag(
        db=db_session, project_id=test_project.id, name="SSR", color="#FFD700", probability=30
    )

    file_a = File(
        project_id=test_project.id, filename="ra.pdf", original_name="ra.pdf",
        file_path="/tmp/ra.pdf", file_size=1024, uploaded_by=1
    )
    file_b = File(
        project_id=test_project.id, filename="ssr.pdf", original_name="ssr.pdf",
        file_path="/tmp/ssr.pdf", file_size=1024, uploaded_by=1
    )
    db_session.add_all([file_a, file_b])
    await db_session.flush()

    await add_gacha_prize(
        db=db_session, gacha_set_id=gacha_set.id,
        name="R Prize", weight=1, file_id=file_a.id, tag_id=tag_a.id
    )
    await add_gacha_prize(
        db=db_session, gacha_set_id=gacha_set.id,
        name="SSR Prize", weight=1, file_id=file_b.id, tag_id=tag_b.id
    )

    # Refresh gacha_set to load the new prizes with their tags
    await db_session.refresh(gacha_set)

    # Activation should succeed
    updated = await update_gacha_set_status(
        db=db_session, gacha_set_id=gacha_set.id, new_status=GachaSetStatus.ACTIVE.value
    )

    assert updated.status == GachaSetStatus.ACTIVE.value


@pytest.mark.asyncio
async def test_roll_gacha_fixed_probability_distribution(
    db_session: AsyncSession,
    test_project: Project,
    test_target: Target
):
    """Test that fixed probability mode respects configured tag probabilities."""
    from app.services.prize_tag import create_tag
    from collections import Counter

    gacha_set = await create_gacha_set(
        db=db_session,
        project_id=test_project.id,
        name="Fixed Dist Test",
        probability_mode=ProbabilityMode.FIXED.value
    )

    # 100% R, 0% SR
    tag_r = await create_tag(
        db=db_session, project_id=test_project.id, name="R", color="#0000FF", probability=100
    )
    tag_sr = await create_tag(
        db=db_session, project_id=test_project.id, name="SR", color="#FF0000", probability=0
    )

    file_r = File(
        project_id=test_project.id, filename="rd.pdf", original_name="rd.pdf",
        file_path="/tmp/rd.pdf", file_size=1024, uploaded_by=1
    )
    file_sr = File(
        project_id=test_project.id, filename="srd.pdf", original_name="srd.pdf",
        file_path="/tmp/srd.pdf", file_size=1024, uploaded_by=1
    )
    db_session.add_all([file_r, file_sr])
    await db_session.flush()

    await add_gacha_prize(
        db=db_session, gacha_set_id=gacha_set.id,
        name="R Win", weight=1, file_id=file_r.id, tag_id=tag_r.id
    )
    await add_gacha_prize(
        db=db_session, gacha_set_id=gacha_set.id,
        name="SR Win", weight=1, file_id=file_sr.id, tag_id=tag_sr.id
    )

    # Refresh gacha_set to load the new prizes with their tags
    await db_session.refresh(gacha_set)
    await update_gacha_set_status(db_session, gacha_set.id, GachaSetStatus.ACTIVE.value)

    # Roll 20 times; all should be R (100% probability)
    result = await roll_gacha(
        db=db_session, gacha_set_id=gacha_set.id, target_id=test_target.id, count=20
    )

    # All results should be the R prize (the SR prize has 0% probability)
    prize_names = [r["prize_name"] for r in result["results"]]
    assert "R Win" in prize_names
    assert "SR Win" not in prize_names
    assert len(prize_names) == 20


# ============== Pity (天井) Tests ==============

@pytest.mark.asyncio
async def test_create_gacha_set_with_pity(
    db_session: AsyncSession,
    test_project: Project
):
    """Test creating a gacha set with pity enabled."""
    gacha_set = await create_gacha_set(
        db=db_session,
        project_id=test_project.id,
        name="Pity Set",
        pity_enabled=True,
        pity_count=10
    )

    assert gacha_set.pity_enabled is True
    assert gacha_set.pity_count == 10


@pytest.mark.asyncio
async def test_roll_gacha_pity_triggers_at_threshold(
    db_session: AsyncSession,
    test_project: Project,
    test_target: Target
):
    """Test that pity triggers when roll count reaches pity_count."""
    gacha_set = await create_gacha_set(
        db=db_session,
        project_id=test_project.id,
        name="Pity Trigger Test",
        draw_mode=DrawMode.EXHAUSTIBLE_TARGET.value,
        pity_enabled=True,
        pity_count=3
    )

    # Add 5 prizes (so there are un-won prizes remaining when pity triggers)
    files = []
    for i in range(5):
        f = File(
            project_id=test_project.id, filename=f"p{i+1}.pdf", original_name=f"p{i+1}.pdf",
            file_path=f"/tmp/p{i+1}.pdf", file_size=1024, uploaded_by=1
        )
        files.append(f)
    db_session.add_all(files)
    await db_session.flush()

    for i, f in enumerate(files):
        await add_gacha_prize(db_session, gacha_set.id, f"Prize{i+1}", 1, file_id=f.id)
    await update_gacha_set_status(db_session, gacha_set.id, GachaSetStatus.ACTIVE.value)

    # Roll 3 times; on the 3rd roll, pity should trigger and give remaining prizes
    result = await roll_gacha(
        db=db_session, gacha_set_id=gacha_set.id, target_id=test_target.id, count=3
    )

    assert result["is_pity"] is True
    # Pity should have awarded remaining prizes (5 total - 3 rolled = 2 pity)
    pity_results = [r for r in result["results"] if r["is_pity"]]
    assert len(pity_results) >= 1


@pytest.mark.asyncio
async def test_roll_gacha_pity_marks_rolls_as_pity(
    db_session: AsyncSession,
    test_project: Project,
    test_target: Target
):
    """Test that pity rolls are saved with is_pity=True in the database."""
    gacha_set = await create_gacha_set(
        db=db_session,
        project_id=test_project.id,
        name="Pity Roll Mark Test",
        draw_mode=DrawMode.EXHAUSTIBLE_TARGET.value,
        pity_enabled=True,
        pity_count=3
    )

    files = []
    for i in range(5):
        f = File(
            project_id=test_project.id, filename=f"pm{i+1}.pdf", original_name=f"pm{i+1}.pdf",
            file_path=f"/tmp/pm{i+1}.pdf", file_size=1024, uploaded_by=1
        )
        files.append(f)
    db_session.add_all(files)
    await db_session.flush()

    for i, f in enumerate(files):
        await add_gacha_prize(db_session, gacha_set.id, f"M{i+1}", 1, file_id=f.id)
    await update_gacha_set_status(db_session, gacha_set.id, GachaSetStatus.ACTIVE.value)

    # Roll 3 times to trigger pity
    await roll_gacha(
        db=db_session, gacha_set_id=gacha_set.id, target_id=test_target.id, count=3
    )

    # Query rolls from DB
    rolls = await db_session.execute(
        select(GachaRoll).where(
            GachaRoll.gacha_set_id == gacha_set.id,
            GachaRoll.target_id == test_target.id
        )
    )
    rolls_list = list(rolls.scalars().all())

    # At least one roll should be a pity roll
    pity_rolls = [r for r in rolls_list if r.is_pity]
    assert len(pity_rolls) >= 1


@pytest.mark.asyncio
async def test_roll_gacha_pity_disabled_does_not_trigger(
    db_session: AsyncSession,
    test_project: Project,
    test_target: Target
):
    """Test that pity is not triggered when pity_enabled is False."""
    gacha_set = await create_gacha_set(
        db=db_session,
        project_id=test_project.id,
        name="No Pity Test",
        draw_mode=DrawMode.REPEATABLE.value,
        pity_enabled=False,
        pity_count=None
    )

    file1 = File(
        project_id=test_project.id, filename="n1.pdf", original_name="n1.pdf",
        file_path="/tmp/n1.pdf", file_size=1024, uploaded_by=1
    )
    db_session.add(file1)
    await db_session.flush()

    await add_gacha_prize(db_session, gacha_set.id, "N1", 1, file_id=file1.id)
    await update_gacha_set_status(db_session, gacha_set.id, GachaSetStatus.ACTIVE.value)

    # Roll 100 times
    result = await roll_gacha(
        db=db_session, gacha_set_id=gacha_set.id, target_id=test_target.id, count=100
    )

    # No pity should be triggered
    assert result["is_pity"] is False
    assert not any(r["is_pity"] for r in result["results"])


@pytest.mark.asyncio
async def test_roll_gacha_pity_only_for_unwon_prizes(
    db_session: AsyncSession,
    test_project: Project,
    test_target: Target
):
    """Test that pity only awards prizes the target has not yet won."""
    gacha_set = await create_gacha_set(
        db=db_session,
        project_id=test_project.id,
        name="Pity Unwon Test",
        draw_mode=DrawMode.EXHAUSTIBLE_TARGET.value,
        pity_enabled=True,
        pity_count=2
    )

    file1 = File(
        project_id=test_project.id, filename="u1.pdf", original_name="u1.pdf",
        file_path="/tmp/u1.pdf", file_size=1024, uploaded_by=1
    )
    file2 = File(
        project_id=test_project.id, filename="u2.pdf", original_name="u2.pdf",
        file_path="/tmp/u2.pdf", file_size=1024, uploaded_by=1
    )
    db_session.add_all([file1, file2])
    await db_session.flush()

    await add_gacha_prize(db_session, gacha_set.id, "U1", 1, file_id=file1.id)
    await add_gacha_prize(db_session, gacha_set.id, "U2", 1, file_id=file2.id)
    await update_gacha_set_status(db_session, gacha_set.id, GachaSetStatus.ACTIVE.value)

    # First, win prize 1
    await roll_gacha(db_session, gacha_set.id, test_target.id, count=1)

    # Then roll to pity (pity_count=2); should only get U2 (not U1)
    result = await roll_gacha(
        db=db_session, gacha_set_id=gacha_set.id, target_id=test_target.id, count=1
    )

    pity_results = [r for r in result["results"] if r["is_pity"]]
    pity_prize_names = [r["prize_name"] for r in pity_results]
    # U1 was already won, so pity should not give it again
    assert "U1" not in pity_prize_names
