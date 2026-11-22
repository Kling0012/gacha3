"""Comp (complete) roll behaviour for the gacha roll endpoint.

The comp flag is requested as ``comp: true`` on the existing roll request.
A comp roll is priced with the gacha set's ``completion_pt`` and grants each
winning prize exactly once.
"""

from sqlalchemy import select

from app.models.distribution import Distribution
from app.models.file import File
from app.models.gacha import GachaPrize, GachaRoll, GachaSet, GachaSetStatus


ROLL_PATH = "/api/projects/{project_id}/gacha-sets/{gacha_set_id}/roll?detail=rolls"
COMPLETION_PT = 500


def _auth(token: str) -> dict:
    return {"Authorization": f"Bearer {token}"}


async def _create_file(
    db_session,
    project_id: int,
    user_id: int,
    name: str,
    *,
    stock_quantity=None,
) -> File:
    file = File(
        project_id=project_id,
        filename=f"{name}.txt",
        original_name=f"{name}.txt",
        file_path=f"/tmp/{name}.txt",
        file_size=1,
        mime_type="text/plain",
        uploaded_by=user_id,
        stock_quantity=stock_quantity,
    )
    db_session.add(file)
    await db_session.flush()
    return file


async def _create_prize(db_session, gacha_set_id: int, name: str, **kwargs) -> GachaPrize:
    prize = GachaPrize(
        gacha_set_id=gacha_set_id,
        name=name,
        weight=kwargs.pop("weight", 1),
        **kwargs,
    )
    db_session.add(prize)
    await db_session.flush()
    return prize


async def _create_gacha(
    db_session,
    project_id: int,
    *,
    name: str,
    draw_mode: str = "repeatable",
    completion_pt=COMPLETION_PT,
) -> GachaSet:
    gacha_set = GachaSet(
        project_id=project_id,
        name=name,
        draw_mode=draw_mode,
        status=GachaSetStatus.ACTIVE.value,
        completion_pt=completion_pt,
    )
    db_session.add(gacha_set)
    await db_session.flush()
    return gacha_set


async def _roll(client, token: str, project_id: int, gacha_set_id: int, payload: dict):
    return await client.post(
        ROLL_PATH.format(project_id=project_id, gacha_set_id=gacha_set_id),
        json=payload,
        headers=_auth(token),
    )


async def test_comp_roll_grants_each_winning_prize_exactly_once(
    client,
    db_session,
    test_user,
    test_user_token,
    test_project,
    test_target,
):
    gacha_set = await _create_gacha(db_session, test_project.id, name="comp-once")
    file_a = await _create_file(db_session, test_project.id, test_user.id, "comp-once-a")
    file_b = await _create_file(db_session, test_project.id, test_user.id, "comp-once-b")
    prize_a = await _create_prize(
        db_session, gacha_set.id, "comp-once-a", file_id=file_a.id, is_lose=False
    )
    prize_b = await _create_prize(
        db_session, gacha_set.id, "comp-once-b", file_id=file_b.id, is_lose=False
    )
    await db_session.commit()

    response = await _roll(
        client, test_user_token, test_project.id, gacha_set.id,
        {"target_id": test_target.id, "comp": True},
    )

    assert response.status_code == 200
    prize_ids = [result["prize_id"] for result in response.json()["results"]]
    assert len(prize_ids) == len(set(prize_ids))
    assert set(prize_ids) == {prize_a.id, prize_b.id}


async def test_comp_roll_excludes_losing_prizes(
    client,
    db_session,
    test_user,
    test_user_token,
    test_project,
    test_target,
):
    gacha_set = await _create_gacha(db_session, test_project.id, name="comp-no-lose")
    file_a = await _create_file(db_session, test_project.id, test_user.id, "comp-no-lose-a")
    await _create_prize(
        db_session, gacha_set.id, "comp-no-lose-win", file_id=file_a.id, is_lose=False
    )
    await _create_prize(
        db_session,
        gacha_set.id,
        "comp-no-lose-lose",
        file_id=None,
        is_lose=True,
        lose_message="はずれ",
    )
    await db_session.commit()

    response = await _roll(
        client, test_user_token, test_project.id, gacha_set.id,
        {"target_id": test_target.id, "comp": True},
    )

    assert response.status_code == 200
    assert [result for result in response.json()["results"] if result["is_lose"]] == []


async def test_comp_roll_charges_completion_pt_once(
    client,
    db_session,
    test_user,
    test_user_token,
    test_project,
    test_target,
):
    gacha_set = await _create_gacha(db_session, test_project.id, name="comp-charge")
    file_a = await _create_file(db_session, test_project.id, test_user.id, "comp-charge-a")
    file_b = await _create_file(db_session, test_project.id, test_user.id, "comp-charge-b")
    await _create_prize(
        db_session, gacha_set.id, "comp-charge-a", file_id=file_a.id, is_lose=False
    )
    await _create_prize(
        db_session, gacha_set.id, "comp-charge-b", file_id=file_b.id, is_lose=False
    )
    await db_session.commit()

    response = await _roll(
        client, test_user_token, test_project.id, gacha_set.id,
        {"target_id": test_target.id, "comp": True},
    )
    assert response.status_code == 200
    assert response.json()["pt_spent"] == COMPLETION_PT

    result = await db_session.execute(
        select(GachaRoll).where(GachaRoll.gacha_set_id == gacha_set.id)
    )
    rolls = list(result.scalars())
    assert rolls, "comp roll must be recorded"
    assert sum(roll.pt_spent for roll in rolls) == COMPLETION_PT


async def test_comp_roll_rejects_count_parameter(
    client,
    db_session,
    test_user,
    test_user_token,
    test_project,
    test_target,
):
    gacha_set = await _create_gacha(db_session, test_project.id, name="comp-count-conflict")
    file_a = await _create_file(
        db_session, test_project.id, test_user.id, "comp-count-conflict-a"
    )
    await _create_prize(
        db_session, gacha_set.id, "comp-count-conflict-a", file_id=file_a.id, is_lose=False
    )
    await db_session.commit()

    response = await _roll(
        client, test_user_token, test_project.id, gacha_set.id,
        {"target_id": test_target.id, "comp": True, "count": 2},
    )

    assert response.status_code == 422


async def test_comp_roll_rejects_pt_parameter(
    client,
    db_session,
    test_user,
    test_user_token,
    test_project,
    test_target,
):
    gacha_set = await _create_gacha(db_session, test_project.id, name="comp-pt-conflict")
    file_a = await _create_file(
        db_session, test_project.id, test_user.id, "comp-pt-conflict-a"
    )
    await _create_prize(
        db_session, gacha_set.id, "comp-pt-conflict-a", file_id=file_a.id, is_lose=False
    )
    await db_session.commit()

    response = await _roll(
        client, test_user_token, test_project.id, gacha_set.id,
        {"target_id": test_target.id, "comp": True, "pt": 100},
    )

    assert response.status_code == 422


async def test_comp_roll_rejects_gacha_without_completion_pt(
    client,
    db_session,
    test_user,
    test_user_token,
    test_project,
    test_target,
):
    gacha_set = await _create_gacha(
        db_session, test_project.id, name="comp-without-pt", completion_pt=None
    )
    file_a = await _create_file(
        db_session, test_project.id, test_user.id, "comp-without-pt-a"
    )
    await _create_prize(
        db_session, gacha_set.id, "comp-without-pt-a", file_id=file_a.id, is_lose=False
    )
    await db_session.commit()

    response = await _roll(
        client, test_user_token, test_project.id, gacha_set.id,
        {"target_id": test_target.id, "comp": True},
    )

    assert response.status_code == 422
    body = response.json()
    assert "errors" not in body, (
        "comp must be rejected because completion_pt is missing, "
        "not by the generic count/pt request validator"
    )


async def test_comp_roll_excludes_out_of_stock_prize_and_reports_name(
    client,
    db_session,
    test_user,
    test_user_token,
    test_project,
    test_target,
):
    gacha_set = await _create_gacha(db_session, test_project.id, name="comp-stock")
    in_stock = await _create_file(
        db_session, test_project.id, test_user.id, "comp-stock-in", stock_quantity=1
    )
    sold_out = await _create_file(
        db_session, test_project.id, test_user.id, "comp-stock-out", stock_quantity=0
    )
    prize_in = await _create_prize(
        db_session, gacha_set.id, "comp-stock-in", file_id=in_stock.id, is_lose=False
    )
    prize_out = await _create_prize(
        db_session, gacha_set.id, "comp-stock-out", file_id=sold_out.id, is_lose=False
    )
    await db_session.commit()

    response = await _roll(
        client, test_user_token, test_project.id, gacha_set.id,
        {"target_id": test_target.id, "comp": True},
    )

    assert response.status_code == 200
    body = response.json()
    assert [result["prize_id"] for result in body["results"]] == [prize_in.id]
    assert prize_out.name in body["stock_out_prize_names"]


async def test_comp_roll_excludes_already_obtained_prize_for_exhaustible_target(
    client,
    db_session,
    test_user,
    test_user_token,
    test_project,
    test_target,
):
    gacha_set = await _create_gacha(
        db_session, test_project.id, name="comp-exhaustible-target",
        draw_mode="exhaustible_target",
    )
    file_a = await _create_file(
        db_session, test_project.id, test_user.id, "comp-exhaustible-target-a"
    )
    file_b = await _create_file(
        db_session, test_project.id, test_user.id, "comp-exhaustible-target-b"
    )
    prize_a = await _create_prize(
        db_session, gacha_set.id, "comp-exhaustible-target-a",
        file_id=file_a.id, is_lose=False,
    )
    prize_b = await _create_prize(
        db_session, gacha_set.id, "comp-exhaustible-target-b",
        file_id=file_b.id, is_lose=False,
    )
    db_session.add(
        GachaRoll(
            gacha_set_id=gacha_set.id,
            target_id=test_target.id,
            gacha_prize_id=prize_a.id,
            roll_number=1,
        )
    )
    await db_session.commit()

    response = await _roll(
        client, test_user_token, test_project.id, gacha_set.id,
        {"target_id": test_target.id, "comp": True},
    )

    assert response.status_code == 200
    assert [result["prize_id"] for result in response.json()["results"]] == [prize_b.id]


async def test_comp_roll_excludes_prize_obtained_by_another_target_for_exhaustible_set(
    client,
    db_session,
    test_user,
    test_user_token,
    test_project,
    test_target,
    test_target2,
):
    gacha_set = await _create_gacha(
        db_session, test_project.id, name="comp-exhaustible-set",
        draw_mode="exhaustible_set",
    )
    file_a = await _create_file(
        db_session, test_project.id, test_user.id, "comp-exhaustible-set-a"
    )
    file_b = await _create_file(
        db_session, test_project.id, test_user.id, "comp-exhaustible-set-b"
    )
    prize_a = await _create_prize(
        db_session, gacha_set.id, "comp-exhaustible-set-a",
        file_id=file_a.id, is_lose=False,
    )
    prize_b = await _create_prize(
        db_session, gacha_set.id, "comp-exhaustible-set-b",
        file_id=file_b.id, is_lose=False,
    )
    db_session.add(
        GachaRoll(
            gacha_set_id=gacha_set.id,
            target_id=test_target2.id,
            gacha_prize_id=prize_a.id,
            roll_number=1,
        )
    )
    await db_session.commit()

    response = await _roll(
        client, test_user_token, test_project.id, gacha_set.id,
        {"target_id": test_target.id, "comp": True},
    )

    assert response.status_code == 200
    assert [result["prize_id"] for result in response.json()["results"]] == [prize_b.id]


async def test_comp_roll_keeps_already_obtained_prize_for_repeatable_gacha(
    client,
    db_session,
    test_user,
    test_user_token,
    test_project,
    test_target,
):
    gacha_set = await _create_gacha(db_session, test_project.id, name="comp-repeatable")
    file_a = await _create_file(
        db_session, test_project.id, test_user.id, "comp-repeatable-a"
    )
    file_b = await _create_file(
        db_session, test_project.id, test_user.id, "comp-repeatable-b"
    )
    prize_a = await _create_prize(
        db_session, gacha_set.id, "comp-repeatable-a", file_id=file_a.id, is_lose=False
    )
    prize_b = await _create_prize(
        db_session, gacha_set.id, "comp-repeatable-b", file_id=file_b.id, is_lose=False
    )
    db_session.add(
        GachaRoll(
            gacha_set_id=gacha_set.id,
            target_id=test_target.id,
            gacha_prize_id=prize_a.id,
            roll_number=1,
        )
    )
    await db_session.commit()

    response = await _roll(
        client, test_user_token, test_project.id, gacha_set.id,
        {"target_id": test_target.id, "comp": True},
    )

    assert response.status_code == 200
    prize_ids = {result["prize_id"] for result in response.json()["results"]}
    assert prize_ids == {prize_a.id, prize_b.id}


async def test_comp_roll_records_comp_kind_on_each_roll(
    client,
    db_session,
    test_user,
    test_user_token,
    test_project,
    test_target,
):
    assert hasattr(GachaRoll, "is_comp"), "GachaRoll must record comp rolls with is_comp"
    gacha_set = await _create_gacha(db_session, test_project.id, name="comp-kind")
    file_a = await _create_file(db_session, test_project.id, test_user.id, "comp-kind-a")
    file_b = await _create_file(db_session, test_project.id, test_user.id, "comp-kind-b")
    await _create_prize(
        db_session, gacha_set.id, "comp-kind-a", file_id=file_a.id, is_lose=False
    )
    await _create_prize(
        db_session, gacha_set.id, "comp-kind-b", file_id=file_b.id, is_lose=False
    )
    await db_session.commit()

    response = await _roll(
        client, test_user_token, test_project.id, gacha_set.id,
        {"target_id": test_target.id, "comp": True},
    )
    assert response.status_code == 200

    result = await db_session.execute(
        select(GachaRoll).where(GachaRoll.gacha_set_id == gacha_set.id)
    )
    rolls = list(result.scalars())
    assert len(rolls) == 2
    assert all(roll.is_comp is True for roll in rolls)


async def test_comp_roll_updates_distribution_with_granted_files(
    client,
    db_session,
    test_user,
    test_user_token,
    test_project,
    test_target,
):
    gacha_set = await _create_gacha(db_session, test_project.id, name="comp-distribution")
    file_a = await _create_file(
        db_session, test_project.id, test_user.id, "comp-distribution-a"
    )
    file_b = await _create_file(
        db_session, test_project.id, test_user.id, "comp-distribution-b"
    )
    await _create_prize(
        db_session, gacha_set.id, "comp-distribution-a", file_id=file_a.id, is_lose=False
    )
    await _create_prize(
        db_session, gacha_set.id, "comp-distribution-b", file_id=file_b.id, is_lose=False
    )
    await db_session.commit()

    response = await _roll(
        client, test_user_token, test_project.id, gacha_set.id,
        {"target_id": test_target.id, "comp": True},
    )
    assert response.status_code == 200

    result = await db_session.execute(
        select(Distribution).where(
            Distribution.target_id == test_target.id,
            Distribution.project_id == test_project.id,
        )
    )
    distribution = result.scalar_one_or_none()
    assert distribution is not None
    assert set(distribution.file_ids) == {file_a.id, file_b.id}
