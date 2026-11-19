import pytest

from app.services import gacha_engine


def apply_total_count_pity(draws, rules, bonus_prizes, cumulative_pull_count):
    applicator = getattr(gacha_engine, "apply_total_count_pity", None)
    if applicator is None:
        pytest.fail("apply_total_count_pity is not implemented")
    return applicator(
        draws=draws,
        rules=rules,
        bonus_prizes=bonus_prizes,
        cumulative_pull_count=cumulative_pull_count,
    )


def draw(prize_id, roll_number):
    return {
        "roll_number": roll_number,
        "prize_id": prize_id,
        "prize_name": f"prize-{prize_id}",
        "is_lose": False,
        "is_pity": False,
        "pity_rule_index": None,
    }


def existing_pity_draw(prize_id, roll_number):
    drawn = draw(prize_id, roll_number)
    drawn["is_pity"] = True
    drawn["pity_rule_index"] = 7
    return drawn


def bonus(prize_id):
    return {
        "prize_id": prize_id,
        "prize_name": f"total-count-bonus-{prize_id}",
        "is_lose": False,
    }


def rule(rule_index, total_count):
    return {
        "index": rule_index,
        "total_count": total_count,
    }


def test_total_count_pity_crossing_threshold_adds_one_bonus_once():
    first_draws = [
        draw(prize_id, roll_number)
        for roll_number, prize_id in enumerate(range(1, 21), start=11)
    ]

    first = apply_total_count_pity(
        draws=first_draws,
        rules=[rule(3, 30)],
        bonus_prizes=[bonus(90)],
        cumulative_pull_count=10,
    )
    second = apply_total_count_pity(
        draws=[
            draw(prize_id, roll_number)
            for roll_number, prize_id in enumerate(range(21, 41), start=31)
        ],
        rules=[rule(3, 30)],
        bonus_prizes=[bonus(90)],
        cumulative_pull_count=30,
    )

    assert [item["prize_id"] for item in first] == [*range(1, 21), 90]
    assert first[-1]["is_pity"] is True
    assert first[-1]["pity_rule_index"] == 3
    assert [item["prize_id"] for item in second] == list(range(21, 41))


def test_total_count_pity_below_threshold_adds_no_bonus():
    draws = [
        draw(prize_id, roll_number)
        for roll_number, prize_id in enumerate(range(1, 20), start=11)
    ]

    result = apply_total_count_pity(
        draws=draws,
        rules=[rule(3, 30)],
        bonus_prizes=[bonus(90)],
        cumulative_pull_count=10,
    )

    assert result == draws


def test_total_count_pity_starting_at_or_over_threshold_does_not_repeat():
    for cumulative_pull_count in (30, 40):
        draws = [
            draw(prize_id, roll_number)
            for roll_number, prize_id in enumerate(
                range(1, 21), start=cumulative_pull_count + 1
            )
        ]

        result = apply_total_count_pity(
            draws=draws,
            rules=[rule(3, 30)],
            bonus_prizes=[bonus(90)],
            cumulative_pull_count=cumulative_pull_count,
        )

        assert result == draws


def test_total_count_pity_preserves_existing_pity_results_when_both_apply():
    draws = [existing_pity_draw(1, 30)]

    result = apply_total_count_pity(
        draws=draws,
        rules=[rule(3, 30)],
        bonus_prizes=[bonus(90)],
        cumulative_pull_count=29,
    )

    assert len(result) == 2
    assert result[0] == draws[0]
    assert result[0]["is_pity"] is True
    assert result[1]["prize_id"] == 90
    assert result[1]["is_pity"] is True
    assert result[1]["pity_rule_index"] == 3
