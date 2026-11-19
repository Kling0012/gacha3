from sqlalchemy import UniqueConstraint, select
from sqlalchemy.exc import IntegrityError

import pytest

from app.models import gacha as gacha_models
from app.models.file import File
from app.models.gacha import DrawMode, GachaPrize, GachaRoll, GachaSet, GachaSetStatus
from app.models.project import Project
from app.models.target import Target
from app.services import gacha_engine
from app.services.download import get_files_for_target


PROCESS_URL = "/api/projects/{project_id}/gacha-sets/{gacha_set_id}/pity-grants/process"


def grant_model():
    model = getattr(gacha_models, "DeferredPityGrant", None)
    if model is None:
        pytest.fail("DeferredPityGrant is not implemented")
    return model


def defer_pity_prizes(db, gacha_set, target, prizes):
    deferred = getattr(gacha_engine, "defer_pity_prizes", None)
    if deferred is None:
        pytest.fail("defer_pity_prizes is not implemented")
    return deferred(
        db=db,
        gacha_set_id=gacha_set.id,
        target_id=target.id,
        prizes=prizes,
    )


def process_deferred_pity_grants(db, gacha_set, target):
    processor = getattr(gacha_engine, "process_deferred_pity_grants", None)
    if processor is None:
        pytest.fail("process_deferred_pity_grants is not implemented")
    return processor(
        db=db,
        gacha_set_id=gacha_set.id,
        target_id=target.id,
    )


def auth_headers(token: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {token}"}


async def create_gacha(
    db,
    project: Project,
    target: Target,
    prize_file: File,
) -> tuple[GachaSet, GachaPrize, GachaPrize]:
    gacha_set = GachaSet(
        project_id=project.id,
        name="Deferred Pity Set",
        draw_mode=DrawMode.REPEATABLE.value,
        probability_mode="weight",
        status=GachaSetStatus.ACTIVE.value,
        pity_enabled=True,
        pity_count=1,
    )
    db.add(gacha_set)
    await db.flush()

    losing_prize = GachaPrize(
        gacha_set_id=gacha_set.id,
        name="Miss",
        weight=100,
        is_lose=True,
        lose_message="Miss",
    )
    winning_prize = GachaPrize(
        gacha_set_id=gacha_set.id,
        name="Deferred Prize",
        weight=1,
        is_lose=False,
        file_id=prize_file.id,
    )
    db.add_all([losing_prize, winning_prize])
    await db.commit()
    return gacha_set, losing_prize, winning_prize


async def all_grants(db):
    model = grant_model()
    result = await db.execute(select(model).order_by(model.id))
    return list(result.scalars().all())


async def pity_rolls(db, gacha_set, target):
    result = await db.execute(
        select(GachaRoll).where(
            GachaRoll.gacha_set_id == gacha_set.id,
            GachaRoll.target_id == target.id,
            GachaRoll.is_pity.is_(True),
        )
    )
    return list(result.scalars().all())


def test_deferred_pity_grant_table_has_defaults_and_duplicate_guard():
    model = grant_model()
    table = model.__table__

    assert table.name == "deferred_pity_grants"
    assert table.columns["gacha_set_id"].nullable is False
    assert table.columns["target_id"].nullable is False
    assert table.columns["gacha_prize_id"].nullable is False
    assert table.columns["status"].default.arg == "pending"
    assert table.columns["attempts"].default.arg == 0
    assert table.columns["granted_at"].nullable is True
    assert any(
        isinstance(constraint, UniqueConstraint)
        and [column.name for column in constraint.columns]
        == ["gacha_set_id", "target_id", "gacha_prize_id"]
        for constraint in table.constraints
    )


async def test_defer_pity_prizes_creates_one_pending_grant(
    db_session,
    test_project,
    test_target,
    test_file,
):
    gacha_set, _, winning_prize = await create_gacha(
        db_session, test_project, test_target, test_file
    )

    grants = await defer_pity_prizes(
        db_session, gacha_set, test_target, [winning_prize]
    )

    assert len(grants) == 1
    assert grants[0].gacha_set_id == gacha_set.id
    assert grants[0].target_id == test_target.id
    assert grants[0].gacha_prize_id == winning_prize.id
    assert grants[0].status == "pending"
    assert grants[0].attempts == 0
    assert grants[0].granted_at is None


async def test_deferred_pity_grant_rejects_duplicate_target_prize(
    db_session,
    test_project,
    test_target,
    test_file,
):
    model = grant_model()
    gacha_set, _, winning_prize = await create_gacha(
        db_session, test_project, test_target, test_file
    )
    grant = model(
        gacha_set_id=gacha_set.id,
        target_id=test_target.id,
        gacha_prize_id=winning_prize.id,
    )
    db_session.add(grant)
    await db_session.commit()
    db_session.add(
        model(
            gacha_set_id=gacha_set.id,
            target_id=test_target.id,
            gacha_prize_id=winning_prize.id,
        )
    )

    with pytest.raises(IntegrityError):
        await db_session.commit()

    await db_session.rollback()


async def test_defer_pity_prizes_skips_prize_target_already_owns(
    db_session,
    test_project,
    test_target,
    test_file,
):
    gacha_set, _, winning_prize = await create_gacha(
        db_session, test_project, test_target, test_file
    )
    db_session.add(
        GachaRoll(
            gacha_set_id=gacha_set.id,
            target_id=test_target.id,
            gacha_prize_id=winning_prize.id,
            roll_number=1,
            is_pity=False,
        )
    )
    await db_session.commit()

    grants = await defer_pity_prizes(
        db_session, gacha_set, test_target, [winning_prize]
    )

    assert grants == []


async def test_roll_api_defers_out_of_stock_pity_prize(
    client,
    db_session,
    test_project,
    test_target,
    test_file,
    test_user_token,
):
    test_file.stock_quantity = 0
    await db_session.commit()
    gacha_set, _, winning_prize = await create_gacha(
        db_session, test_project, test_target, test_file
    )

    response = await client.post(
        f"/api/projects/{test_project.id}/gacha-sets/{gacha_set.id}/roll",
        json={"target_id": test_target.id, "count": 1},
        headers=auth_headers(test_user_token),
    )

    assert response.status_code == 200
    grants = await all_grants(db_session)
    assert [(grant.gacha_prize_id, grant.status) for grant in grants] == [
        (winning_prize.id, "pending")
    ]
    assert await pity_rolls(db_session, gacha_set, test_target) == []


async def test_pending_deferred_pity_grant_is_not_downloadable(
    db_session,
    test_project,
    test_target,
    test_file,
):
    gacha_set, _, winning_prize = await create_gacha(
        db_session, test_project, test_target, test_file
    )
    await defer_pity_prizes(
        db_session, gacha_set, test_target, [winning_prize]
    )

    files = await get_files_for_target(db_session, test_target.id)

    assert files == []


async def test_processing_deferred_grant_without_stock_stays_pending(
    db_session,
    test_project,
    test_target,
    test_file,
):
    test_file.stock_quantity = 0
    await db_session.commit()
    gacha_set, _, winning_prize = await create_gacha(
        db_session, test_project, test_target, test_file
    )
    await defer_pity_prizes(
        db_session, gacha_set, test_target, [winning_prize]
    )

    await process_deferred_pity_grants(db_session, gacha_set, test_target)

    grant = (await all_grants(db_session))[0]
    assert grant.status == "pending"
    assert grant.attempts == 1
    assert grant.granted_at is None
    assert await pity_rolls(db_session, gacha_set, test_target) == []


async def test_processing_deferred_grant_with_stock_creates_one_pity_roll(
    db_session,
    test_project,
    test_target,
    test_file,
):
    test_file.stock_quantity = 1
    await db_session.commit()
    gacha_set, _, winning_prize = await create_gacha(
        db_session, test_project, test_target, test_file
    )
    await defer_pity_prizes(
        db_session, gacha_set, test_target, [winning_prize]
    )

    await process_deferred_pity_grants(db_session, gacha_set, test_target)

    grant = (await all_grants(db_session))[0]
    rolls = await pity_rolls(db_session, gacha_set, test_target)
    await db_session.refresh(test_file)
    files = await get_files_for_target(db_session, test_target.id)
    assert grant.status == "granted"
    assert grant.granted_at is not None
    assert [roll.gacha_prize_id for roll in rolls] == [winning_prize.id]
    assert test_file.stock_quantity == 0
    assert [file.id for file in files] == [test_file.id]


async def test_processing_deferred_grant_twice_creates_only_one_roll(
    db_session,
    test_project,
    test_target,
    test_file,
):
    test_file.stock_quantity = 1
    await db_session.commit()
    gacha_set, _, winning_prize = await create_gacha(
        db_session, test_project, test_target, test_file
    )
    await defer_pity_prizes(
        db_session, gacha_set, test_target, [winning_prize]
    )

    await process_deferred_pity_grants(db_session, gacha_set, test_target)
    await process_deferred_pity_grants(db_session, gacha_set, test_target)

    assert len(await pity_rolls(db_session, gacha_set, test_target)) == 1


async def test_processing_skips_roll_when_target_already_owns_file(
    db_session,
    test_project,
    test_target,
    test_file,
):
    test_file.stock_quantity = 1
    await db_session.commit()
    model = grant_model()
    gacha_set, _, winning_prize = await create_gacha(
        db_session, test_project, test_target, test_file
    )
    db_session.add(
        GachaRoll(
            gacha_set_id=gacha_set.id,
            target_id=test_target.id,
            gacha_prize_id=winning_prize.id,
            roll_number=1,
            is_pity=False,
        )
    )
    db_session.add(
        model(
            gacha_set_id=gacha_set.id,
            target_id=test_target.id,
            gacha_prize_id=winning_prize.id,
        )
    )
    await db_session.commit()

    await process_deferred_pity_grants(db_session, gacha_set, test_target)

    grant = (await all_grants(db_session))[0]
    rolls = await db_session.execute(select(GachaRoll))
    await db_session.refresh(test_file)
    assert grant.status == "granted"
    assert len(list(rolls.scalars().all())) == 1
    assert test_file.stock_quantity == 1


async def test_process_api_owner_grants_pending_deferred_pity(
    client,
    db_session,
    test_project,
    test_target,
    test_file,
    test_user_token,
):
    test_file.stock_quantity = 1
    await db_session.commit()
    gacha_set, _, winning_prize = await create_gacha(
        db_session, test_project, test_target, test_file
    )
    await defer_pity_prizes(
        db_session, gacha_set, test_target, [winning_prize]
    )

    response = await client.post(
        PROCESS_URL.format(
            project_id=test_project.id,
            gacha_set_id=gacha_set.id,
        ),
        headers=auth_headers(test_user_token),
    )

    assert response.status_code == 200
    assert response.json() == {"granted_count": 1, "pending_count": 0}
    assert (await all_grants(db_session))[0].status == "granted"


async def test_process_api_non_owner_returns_403(
    client,
    db_session,
    test_project,
    test_target,
    test_file,
    test_other_user_token,
):
    gacha_set, _, winning_prize = await create_gacha(
        db_session, test_project, test_target, test_file
    )
    await defer_pity_prizes(
        db_session, gacha_set, test_target, [winning_prize]
    )

    response = await client.post(
        PROCESS_URL.format(
            project_id=test_project.id,
            gacha_set_id=gacha_set.id,
        ),
        headers=auth_headers(test_other_user_token),
    )

    assert response.status_code == 403
    assert (await all_grants(db_session))[0].status == "pending"
