"""Deferred pity grants: behavior contract (tests only, no implementation).

Contract decided here:

* ``app.models.gacha.PityGrant`` is the new table model. It is registered in
  ``app.database.Base.metadata`` and exposes ``gacha_set_id``, ``target_id``
  and ``status`` (``"pending"`` while deferred, ``"granted"`` once delivered).
* ``app.services.gacha_engine.roll_gacha`` keeps its current signature and is
  the only entry point used below. When pity triggers but no prize can be
  granted (out of stock), the grant is recorded as ``pending`` instead of
  being silently dropped.
* A later real roll for the same target/set delivers outstanding pending
  grants once stock is available, flips them to ``granted`` and writes exactly
  one ``is_pity`` roll per grant.
"""

import pytest
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.database import Base
from app.models import gacha as gacha_models
from app.models.file import File
from app.models.gacha import DrawMode, GachaPrize, GachaRoll, GachaSet, GachaSetStatus
from app.models.project import Project
from app.models.target import Target
from app.models.user import User
from app.services.gacha_engine import roll_gacha


def _pity_grant_model():
    model = getattr(gacha_models, "PityGrant", None)
    if model is None:
        pytest.fail("app.models.gacha.PityGrant is not implemented")
    return model


async def _grants(db: AsyncSession):
    model = _pity_grant_model()
    result = await db.execute(select(model).order_by(model.id))
    return list(result.scalars().all())


def _status(grant) -> str:
    value = grant.status
    return getattr(value, "value", value)


async def _make_file(
    db: AsyncSession, project: Project, user: User, *, name: str, stock
) -> File:
    file = File(
        project_id=project.id,
        filename=f"{name}.pdf",
        original_name=f"{name}.pdf",
        file_path=f"/tmp/{name}.pdf",
        file_size=1024,
        mime_type="application/pdf",
        uploaded_by=user.id,
        stock_quantity=stock,
    )
    db.add(file)
    await db.commit()
    await db.refresh(file)
    return file


async def _make_set(
    db: AsyncSession,
    project: Project,
    user: User,
    *,
    stock,
    pity_count: int = 1,
    file_count: int = 1,
):
    gacha_set = GachaSet(
        project_id=project.id,
        name="Deferred Pity Gacha",
        draw_mode=DrawMode.EXHAUSTIBLE_TARGET.value,
        probability_mode="weight",
        status=GachaSetStatus.ACTIVE.value,
        pity_enabled=True,
        pity_count=pity_count,
    )
    db.add(gacha_set)
    await db.commit()

    files = []
    for index in range(file_count):
        file = await _make_file(
            db, project, user, name=f"deferred-prize-{index}", stock=stock
        )
        files.append(file)
        db.add(
            GachaPrize(
                gacha_set_id=gacha_set.id,
                file_id=file.id,
                name=f"Prize {index}",
                weight=1,
                is_lose=False,
            )
        )
    await db.commit()
    await db.refresh(gacha_set)
    return gacha_set, files


async def _pity_roll_count(db: AsyncSession, gacha_set_id: int, target_id: int) -> int:
    return await db.scalar(
        select(func.count(GachaRoll.id)).where(
            GachaRoll.gacha_set_id == gacha_set_id,
            GachaRoll.target_id == target_id,
            GachaRoll.is_pity == True,
        )
    )


@pytest.mark.asyncio
async def test_pity_grant_table_registered_in_metadata():
    model = _pity_grant_model()
    assert model.__tablename__ in Base.metadata.tables


@pytest.mark.asyncio
async def test_roll_pity_without_candidates_creates_pending_grant(
    db_session, test_project, test_user, test_target
):
    gacha_set, _ = await _make_set(db_session, test_project, test_user, stock=0)

    result = await roll_gacha(db_session, gacha_set.id, test_target.id, count=1)

    assert result["is_pity"] is True
    grants = await _grants(db_session)
    assert len(grants) == 1
    assert grants[0].gacha_set_id == gacha_set.id
    assert grants[0].target_id == test_target.id


@pytest.mark.asyncio
async def test_roll_pity_without_candidates_defers_instead_of_granting(
    db_session, test_project, test_user, test_target
):
    gacha_set, _ = await _make_set(db_session, test_project, test_user, stock=0)

    result = await roll_gacha(db_session, gacha_set.id, test_target.id, count=1)

    assert not any(item["is_pity"] for item in result["results"])
    assert await _pity_roll_count(db_session, gacha_set.id, test_target.id) == 0
    grants = await _grants(db_session)
    assert [_status(grant) for grant in grants] == ["pending"]


@pytest.mark.asyncio
async def test_pending_grant_status_is_pending_on_creation(
    db_session, test_project, test_user, test_target
):
    gacha_set, _ = await _make_set(db_session, test_project, test_user, stock=0)

    await roll_gacha(db_session, gacha_set.id, test_target.id, count=1)

    grants = await _grants(db_session)
    assert [_status(grant) for grant in grants] == ["pending"]


@pytest.mark.asyncio
async def test_restock_then_roll_marks_pending_grant_granted(
    db_session, test_project, test_user, test_target
):
    gacha_set, files = await _make_set(db_session, test_project, test_user, stock=0)
    await roll_gacha(db_session, gacha_set.id, test_target.id, count=1)

    files[0].stock_quantity = 2
    await db_session.commit()
    await roll_gacha(db_session, gacha_set.id, test_target.id, count=1)

    grants = await _grants(db_session)
    assert [_status(grant) for grant in grants] == ["granted"]


@pytest.mark.asyncio
async def test_restock_then_roll_creates_single_pity_roll(
    db_session, test_project, test_user, test_target
):
    gacha_set, files = await _make_set(db_session, test_project, test_user, stock=0)
    await roll_gacha(db_session, gacha_set.id, test_target.id, count=1)

    files[0].stock_quantity = 2
    await db_session.commit()
    await roll_gacha(db_session, gacha_set.id, test_target.id, count=1)

    assert await _pity_roll_count(db_session, gacha_set.id, test_target.id) == 1


@pytest.mark.asyncio
async def test_restock_then_roll_consumes_one_stock_for_deferred_grant(
    db_session, test_project, test_user, test_target
):
    gacha_set, files = await _make_set(db_session, test_project, test_user, stock=0)
    await roll_gacha(db_session, gacha_set.id, test_target.id, count=1)

    files[0].stock_quantity = 2
    await db_session.commit()
    await roll_gacha(db_session, gacha_set.id, test_target.id, count=1)

    pity_roll = await db_session.scalar(
        select(GachaRoll).where(
            GachaRoll.gacha_set_id == gacha_set.id,
            GachaRoll.target_id == test_target.id,
            GachaRoll.is_pity == True,
        )
    )
    assert pity_roll is not None
    prize = await db_session.get(GachaPrize, pity_roll.gacha_prize_id)
    assert prize.file_id == files[0].id
    await db_session.refresh(files[0])
    assert files[0].stock_quantity == 1


@pytest.mark.asyncio
async def test_repeated_roll_without_candidates_keeps_single_pending_grant(
    db_session, test_project, test_user, test_target
):
    gacha_set, _ = await _make_set(db_session, test_project, test_user, stock=0)

    await roll_gacha(db_session, gacha_set.id, test_target.id, count=1)
    await roll_gacha(db_session, gacha_set.id, test_target.id, count=1)

    grants = await _grants(db_session)
    assert len(grants) == 1
    assert _status(grants[0]) == "pending"


@pytest.mark.asyncio
async def test_roll_after_grant_does_not_duplicate_pity_roll(
    db_session, test_project, test_user, test_target
):
    gacha_set, files = await _make_set(db_session, test_project, test_user, stock=0)
    await roll_gacha(db_session, gacha_set.id, test_target.id, count=1)

    files[0].stock_quantity = 5
    await db_session.commit()
    await roll_gacha(db_session, gacha_set.id, test_target.id, count=1)
    await roll_gacha(db_session, gacha_set.id, test_target.id, count=1)

    assert await _pity_roll_count(db_session, gacha_set.id, test_target.id) == 1


@pytest.mark.asyncio
async def test_pity_with_candidates_grants_immediately_without_pending(
    db_session, test_project, test_user, test_target
):
    gacha_set, _ = await _make_set(
        db_session, test_project, test_user, stock=None, file_count=2
    )

    result = await roll_gacha(db_session, gacha_set.id, test_target.id, count=1)

    assert any(item["is_pity"] for item in result["results"])
    assert await _grants(db_session) == []


@pytest.mark.asyncio
async def test_test_mode_pity_without_candidates_persists_nothing(
    db_session, test_project, test_user, test_target
):
    gacha_set, _ = await _make_set(db_session, test_project, test_user, stock=0)

    await roll_gacha(db_session, gacha_set.id, test_target.id, count=1, is_test=True)

    assert await _grants(db_session) == []


@pytest.mark.asyncio
async def test_pending_grants_are_scoped_per_target(
    db_session, test_project, test_user, test_target, test_target2
):
    gacha_set, _ = await _make_set(db_session, test_project, test_user, stock=0)

    await roll_gacha(db_session, gacha_set.id, test_target.id, count=1)
    await roll_gacha(db_session, gacha_set.id, test_target2.id, count=1)

    grants = await _grants(db_session)
    assert sorted(grant.target_id for grant in grants) == sorted(
        [test_target.id, test_target2.id]
    )
