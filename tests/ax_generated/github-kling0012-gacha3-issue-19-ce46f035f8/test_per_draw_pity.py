import pytest

from app.services import gacha_engine


def apply_per_draw_pity(draws, rules, replacement_prizes):
    applicator = getattr(gacha_engine, "apply_per_draw_pity", None)
    if applicator is None:
        pytest.fail("apply_per_draw_pity is not implemented")
    return applicator(
        draws=draws,
        rules=rules,
        replacement_prizes=replacement_prizes,
    )


def draw(prize_id, tag_id, roll_number, *, is_lose=False):
    return {
        "roll_number": roll_number,
        "prize_id": prize_id,
        "prize_name": f"prize-{prize_id}",
        "tag_id": tag_id,
        "is_lose": is_lose,
        "is_pity": False,
        "pity_rule_index": None,
    }


def replacement(prize_id, tag_id):
    return {
        "prize_id": prize_id,
        "prize_name": f"replacement-{prize_id}",
        "tag_id": tag_id,
        "is_lose": False,
    }


def rule(rule_index, draw_count, minimum_count, tag_ids):
    return {
        "index": rule_index,
        "draw_count": draw_count,
        "minimum_count": minimum_count,
        "tag_ids": tag_ids,
    }


def test_per_draw_pity_reaches_threshold_replaces_trailing_low_draw():
    draws = [
        draw(1, 100, 1),
        draw(2, 100, 2),
        draw(3, 100, 3),
    ]

    result = apply_per_draw_pity(
        draws=draws,
        rules=[rule(0, 3, 1, [200])],
        replacement_prizes=[replacement(10, 200)],
    )

    assert [item["prize_id"] for item in result] == [1, 2, 10]


def test_per_draw_pity_below_threshold_keeps_all_draws():
    draws = [
        draw(1, 100, 1),
        draw(2, 100, 2),
    ]

    result = apply_per_draw_pity(
        draws=draws,
        rules=[rule(0, 3, 1, [200])],
        replacement_prizes=[replacement(10, 200)],
    )

    assert result == draws


def test_per_draw_pity_existing_qualifying_draw_prevents_replacement():
    draws = [
        draw(1, 100, 1),
        draw(2, 100, 2),
        draw(3, 200, 3),
        draw(4, 100, 4),
        draw(5, 100, 5),
    ]

    result = apply_per_draw_pity(
        draws=draws,
        rules=[rule(0, 5, 1, [200])],
        replacement_prizes=[replacement(10, 200)],
    )

    assert result == draws


def test_per_draw_pity_minimum_count_replaces_only_missing_qualifying_draws():
    draws = [
        draw(1, 100, 1),
        draw(2, 200, 2),
        draw(3, 100, 3),
        draw(4, 100, 4),
        draw(5, 100, 5),
    ]

    result = apply_per_draw_pity(
        draws=draws,
        rules=[rule(0, 5, 2, [200])],
        replacement_prizes=[
            replacement(10, 200),
            replacement(11, 200),
        ],
    )

    assert [item["prize_id"] for item in result] == [1, 2, 3, 10, 5]


def test_per_draw_pity_marks_replacement_with_rule_index():
    draws = [
        draw(1, 100, 1),
        draw(2, 100, 2),
        draw(3, 100, 3),
    ]

    result = apply_per_draw_pity(
        draws=draws,
        rules=[rule(4, 3, 1, [200])],
        replacement_prizes=[replacement(10, 200)],
    )

    assert result[-1]["is_pity"] is True
    assert result[-1]["pity_rule_index"] == 4
    assert result[0]["is_pity"] is False
    assert result[0]["pity_rule_index"] is None


def test_per_draw_pity_without_rules_keeps_existing_results():
    draws = [
        draw(1, 100, 1),
        draw(2, 100, 2),
        draw(3, 100, 3),
    ]

    result = apply_per_draw_pity(
        draws=draws,
        rules=[],
        replacement_prizes=[replacement(10, 200)],
    )

    assert result == draws


def test_per_draw_pity_without_replacement_prize_keeps_existing_results():
    draws = [
        draw(1, 100, 1),
        draw(2, 100, 2),
        draw(3, 100, 3),
    ]

    result = apply_per_draw_pity(
        draws=draws,
        rules=[rule(0, 3, 1, [200])],
        replacement_prizes=[],
    )

    assert result == draws


def test_per_draw_pity_replacement_preserves_roll_number_and_result_count():
    draws = [
        draw(1, 100, 7),
        draw(2, 100, 8),
        draw(3, 100, 9),
    ]

    result = apply_per_draw_pity(
        draws=draws,
        rules=[rule(0, 3, 1, [200])],
        replacement_prizes=[replacement(10, 200)],
    )

    assert len(result) == 3
    assert [item["roll_number"] for item in result] == [7, 8, 9]
