def convert_pt_to_rolls(
    pt: int,
    pt_per_roll: int,
    bundles: list[dict],
) -> tuple[int, int, int]:
    options = [(1, pt_per_roll)]
    options.extend(
        (bundle["bundle_count"], bundle["bundle_price"])
        for bundle in bundles
    )

    costs: list[int | None] = [0] + [None] * 1000
    for rolls in range(1, 1001):
        costs[rolls] = min(
            cost + price
            for count, price in options
            if count <= rolls and (cost := costs[rolls - count]) is not None
        )

    maximum_rolls = max(
        rolls
        for rolls, cost in enumerate(costs)
        if cost is not None and cost <= pt
    )
    if maximum_rolls == 0:
        raise ValueError("Points are not enough for one roll")

    if any(
        rolls + count > 1000
        and (cost := costs[rolls]) is not None
        and cost + price <= pt
        for rolls in range(1001)
        for count, price in options
    ):
        raise ValueError("Roll count exceeds 1000")

    spent = costs[maximum_rolls]
    return maximum_rolls, spent, pt - spent
