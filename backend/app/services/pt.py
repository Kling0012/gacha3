# 連数に上限は無い（2026-11-22 利用者「1000 の上限を無くして」）。1 万連・何百万 pt でも軽く出すため、
# 一番割安な買い方（1 回の pt / 連数が最小）を k 連 p pt として、それ以外の買い方は合計 k 個未満で足りる
# （k 個以上あれば連数の和が k の倍数になる組が必ずあり、割安な買い方に置き換えても高くならない）。
# だから s < (k-1)×最大の連数 までだけ普通に表を作り、残りは割安な買い方を何回か足す形で全部の連数が出る。
def _plan(pt_per_roll: int, options: list[tuple[int, int]]):
    opts = [(1, pt_per_roll)] + [(c, p) for c, p in options if c >= 1]
    k, p = min(opts, key=lambda o: (o[1] / o[0], o[0]))
    size = (k - 1) * max(c for c, _ in opts)
    dp = [0] + [0] * size
    for r in range(1, size + 1):
        dp[r] = min(dp[r - c] + q for c, q in opts if c <= r)
    return k, p, dp


def _cost(r: int, k: int, p: int, dp: list[int]) -> int:
    best = None
    s = r % k
    while s < len(dp) and s <= r:
        c = dp[s] + (r - s) // k * p
        best = c if best is None or c < best else best
        s += k
    return best


def convert_pt_to_rolls(
    pt: int,
    pt_per_roll: int,
    bundles: list[dict],
) -> tuple[int, int, int]:
    """pt で引ける一番多い連数（同じ連数なら使う pt が少ない方）。上限なし。"""
    k, p, dp = _plan(pt_per_roll, [(int(b["bundle_count"]), int(b["bundle_price"])) for b in bundles])
    best = 0
    for s, c in enumerate(dp):
        if c <= pt:
            best = max(best, s + (pt - c) // p * k)
    if best == 0:
        raise ValueError("Points are not enough for one roll")
    spent = _cost(best, k, p, dp)
    return best, spent, pt - spent


def cost_for_rolls(rolls: int, pt_per_roll: int | None, bundles: list[dict]) -> int:
    """ちょうど rolls 連を引くときに記録する pt（2026-11-21 利用者決定: 回す画面は連数を打つ）。
    1 回の値段とまとめ買い（任意）の一番安い組み合わせ。値段が無ければ 0。"""
    if not pt_per_roll or rolls <= 0:
        return 0
    k, p, dp = _plan(pt_per_roll, [(int(b["rolls"]), int(b["pt"])) for b in bundles or []])
    return _cost(rolls, k, p, dp)
