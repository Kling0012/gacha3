"""Real API contract for weight-based probability display."""

import pytest
from httpx import AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.gacha import DrawMode, GachaPrize, GachaSet, GachaSetStatus
from app.models.prize_tag import PrizeTag
from app.models.project import Project


def _headers(token: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {token}"}


async def _create_weight_set(
    db_session: AsyncSession,
    project: Project,
    prizes: list[dict],
) -> GachaSet:
    gacha_set = GachaSet(
        project_id=project.id,
        name="Weight Probability Set",
        draw_mode=DrawMode.REPEATABLE.value,
        probability_mode="weight",
        status=GachaSetStatus.DRAFT.value,
    )
    db_session.add(gacha_set)
    await db_session.flush()

    for prize_data in prizes:
        db_session.add(GachaPrize(gacha_set_id=gacha_set.id, **prize_data))

    await db_session.commit()
    await db_session.refresh(gacha_set, attribute_names=["prizes", "rolls"])
    return gacha_set


async def _get_set(
    client: AsyncClient,
    project: Project,
    gacha_set: GachaSet,
    token: str,
) -> dict:
    response = await client.get(
        f"/api/projects/{project.id}/gacha-sets/{gacha_set.id}",
        headers=_headers(token),
    )
    assert response.status_code == 200, response.text
    return response.json()


@pytest.mark.asyncio
async def test_weight_mode_api_yields_prize_percentages_from_weights(
    client: AsyncClient,
    db_session: AsyncSession,
    test_user_token: str,
    test_project: Project,
):
    gacha_set = await _create_weight_set(
        db_session,
        test_project,
        [
            {"name": "Prize A", "weight": 30, "is_lose": False},
            {"name": "Prize B", "weight": 20, "is_lose": False},
            {"name": "Lose", "weight": 50, "is_lose": True},
        ],
    )

    response = await _get_set(client, test_project, gacha_set, test_user_token)
    probabilities = {prize["name"]: prize["calculated_probability"] for prize in response["prizes"]}

    assert probabilities == {
        "Prize A": pytest.approx(30.0),
        "Prize B": pytest.approx(20.0),
        "Lose": pytest.approx(50.0),
    }
    assert sum(probabilities.values()) == pytest.approx(100.0)


@pytest.mark.asyncio
async def test_weight_mode_api_yields_rarity_probability_total_from_weights(
    client: AsyncClient,
    db_session: AsyncSession,
    test_user_token: str,
    test_project: Project,
):
    rare_tag = PrizeTag(
        project_id=test_project.id,
        name="example-rare",
        probability=None,
        sort_order=1,
    )
    common_tag = PrizeTag(
        project_id=test_project.id,
        name="example-common",
        probability=None,
        sort_order=2,
    )
    db_session.add_all([rare_tag, common_tag])
    await db_session.flush()

    gacha_set = await _create_weight_set(
        db_session,
        test_project,
        [
            {"name": "Rare 1", "weight": 25, "is_lose": False, "tag_id": rare_tag.id},
            {"name": "Rare 2", "weight": 15, "is_lose": False, "tag_id": rare_tag.id},
            {"name": "Common", "weight": 10, "is_lose": False, "tag_id": common_tag.id},
            {"name": "Lose", "weight": 50, "is_lose": True},
        ],
    )

    response = await _get_set(client, test_project, gacha_set, test_user_token)
    rarity_totals: dict[int, float] = {}
    for prize in response["prizes"]:
        assert prize["calculated_probability"] is not None
        tag_id = prize["tag_id"]
        if tag_id is not None:
            rarity_totals[tag_id] = rarity_totals.get(tag_id, 0.0) + prize["calculated_probability"]

    assert rarity_totals[rare_tag.id] == pytest.approx(40.0)
    assert rarity_totals[common_tag.id] == pytest.approx(10.0)


@pytest.mark.asyncio
async def test_weight_mode_api_does_not_render_zero_weight_as_hidden_loss(
    client: AsyncClient,
    db_session: AsyncSession,
    test_user_token: str,
    test_project: Project,
):
    gacha_set = await _create_weight_set(
        db_session,
        test_project,
        [
            {"name": "Weight 7", "weight": 7, "is_lose": False},
            {"name": "Weight 3 Lose", "weight": 3, "is_lose": True},
        ],
    )

    response = await _get_set(client, test_project, gacha_set, test_user_token)
    probabilities = {prize["name"]: prize["calculated_probability"] for prize in response["prizes"]}

    assert response["total_weight"] == 10
    assert probabilities == {
        "Weight 7": pytest.approx(70.0),
        "Weight 3 Lose": pytest.approx(30.0),
    }


@pytest.mark.asyncio
async def test_fixed_mode_api_keeps_calculated_probabilities_unchanged(
    client: AsyncClient,
    db_session: AsyncSession,
    test_user_token: str,
    test_project: Project,
):
    rare_tag = PrizeTag(
        project_id=test_project.id,
        name="example-fixed-rare",
        probability=70,
        sort_order=1,
    )
    common_tag = PrizeTag(
        project_id=test_project.id,
        name="example-fixed-common",
        probability=30,
        sort_order=2,
    )
    db_session.add_all([rare_tag, common_tag])
    await db_session.flush()

    gacha_set = GachaSet(
        project_id=test_project.id,
        name="Fixed Probability Set",
        draw_mode=DrawMode.REPEATABLE.value,
        probability_mode="fixed",
        status=GachaSetStatus.DRAFT.value,
    )
    db_session.add(gacha_set)
    await db_session.flush()
    db_session.add_all(
        [
            GachaPrize(
                gacha_set_id=gacha_set.id,
                name="Fixed Common 1",
                weight=40,
                is_lose=False,
                tag_id=common_tag.id,
            ),
            GachaPrize(
                gacha_set_id=gacha_set.id,
                name="Fixed Common 2",
                weight=40,
                is_lose=False,
                tag_id=common_tag.id,
            ),
            GachaPrize(
                gacha_set_id=gacha_set.id,
                name="Fixed Rare",
                weight=20,
                is_lose=False,
                tag_id=rare_tag.id,
            ),
        ]
    )
    await db_session.commit()
    await db_session.refresh(gacha_set, attribute_names=["prizes", "rolls"])

    response = await _get_set(client, test_project, gacha_set, test_user_token)
    probabilities = {prize["name"]: prize["calculated_probability"] for prize in response["prizes"]}

    assert probabilities == {
        "Fixed Common 1": pytest.approx(15.0),
        "Fixed Common 2": pytest.approx(15.0),
        "Fixed Rare": pytest.approx(70.0),
    }
