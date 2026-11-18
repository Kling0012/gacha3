import pytest

from app.services import gacha_engine


def apply_every_n_pity(draws, rules, bonus_prizes, cumulative_pull_count):
    applicator = getattr(gacha_engine, "apply_every_n_pity", None)
    if applicator is None:
        pytest.fail("apply_every_n_pity is not implemented")
    return applicator(
        draws=draws,
        rules=rules,
        bonus_prizes=bonus_prizes,
        cumulative_pull_count=cumulative_pull_count,
    )


def draw(prize_id, roll_number, *, is_pity=False, pity_rule_index=None):
    return {
        "roll_number": roll_number,
        "prize_id": prize_id,
        "prize_name": f"prize-{prize_id}",
        "tag_id": 100,
        "is_lose": False,
        "is_pity": is_pity,
        "pity_rule_index": pity_rule_index,
    }


def bonus(prize_id, tag_id=100):
    return {
        "prize_id": prize_id,
        "prize_name": f"bonus-{prize_id}",
        "tag_id": tag_id,
        "is_lose": False,
    }


def rule(rule_index, every_n):
    return {
        "index": rule_index,
        "every_n": every_n,
    }


def test_every_n_pity_crossing_multiple_adds_one_bonus_result():
    draws = [
        draw(1, 3),
    ]

    result = apply_every_n_pity(
        draws=draws,
        rules=[rule(0, 3)],
        bonus_prizes=[bonus(10)],
        cumulative_pull_count=2,
    )

    assert [item["prize_id"] for item in result] == [1, 10]


def test_every_n_pity_below_next_multiple_keeps_existing_results():
    draws = [
        draw(1, 1),
        draw(2, 2),
    ]

    result = apply_every_n_pity(
        draws=draws,
        rules=[rule(0, 3)],
        bonus_prizes=[bonus(10)],
        cumulative_pull_count=0,
    )

    assert result == draws


def test_every_n_pity_starting_on_multiple_does_not_add_without_new_crossing():
    draws = [
        draw(1, 4),
        draw(2, 5),
    ]

    result = apply_every_n_pity(
        draws=draws,
        rules=[rule(0, 3)],
        bonus_prizes=[bonus(10)],
        cumulative_pull_count=3,
    )

    assert result == draws


def test_every_n_pity_batch_crossing_two_multiples_adds_result_per_crossing():
    draws = [
        draw(1, 1),
        draw(2, 2),
        draw(3, 3),
        draw(4, 4),
        draw(5, 5),
    ]

    result = apply_every_n_pity(
        draws=draws,
        rules=[rule(0, 3)],
        bonus_prizes=[bonus(10), bonus(11)],
        cumulative_pull_count=0,
    )

    assert [item["prize_id"] for item in result] == [1, 2, 3, 4, 5, 10, 11]


def test_every_n_pity_marks_added_result_with_rule_index():
    draws = [
        draw(1, 3),
    ]

    result = apply_every_n_pity(
        draws=draws,
        rules=[rule(7, 3)],
        bonus_prizes=[bonus(10)],
        cumulative_pull_count=2,
    )

    assert result[-1]["is_pity"] is True
    assert result[-1]["pity_rule_index"] == 7
    assert result[0]["is_pity"] is False
    assert result[0]["pity_rule_index"] is None


def test_every_n_pity_multiple_rules_each_add_one_result_at_boundary():
    draws = [
        draw(1, 3),
    ]

    result = apply_every_n_pity(
        draws=draws,
        rules=[rule(0, 3), rule(2, 3)],
        bonus_prizes=[bonus(10), bonus(11)],
        cumulative_pull_count=2,
    )

    assert [item["prize_id"] for item in result] == [1, 10, 11]
    assert result[-2]["pity_rule_index"] == 0
    assert result[-1]["pity_rule_index"] == 2


def test_every_n_pity_without_bonus_prize_keeps_existing_results():
    draws = [
        draw(1, 3),
    ]

    result = apply_every_n_pity(
        draws=draws,
        rules=[rule(0, 3)],
        bonus_prizes=[],
        cumulative_pull_count=2,
    )

    assert result == draws


def test_every_n_pity_without_rules_keeps_existing_results():
    draws = [
        draw(1, 1),
        draw(2, 2),
    ]

    result = apply_every_n_pity(
        draws=draws,
        rules=[],
        bonus_prizes=[bonus(10)],
        cumulative_pull_count=0,
    )

    assert result == draws


def test_every_n_pity_preserves_existing_draws_and_input_objects():
    draws = [
        draw(1, 3, is_pity=True, pity_rule_index=4),
    ]
    original = [dict(item) for item in draws]

    result = apply_every_n_pity(
        draws=draws,
        rules=[rule(0, 3)],
        bonus_prizes=[bonus(10)],
        cumulative_pull_count=2,
    )

    assert result[:1] == original
    assert draws == original
