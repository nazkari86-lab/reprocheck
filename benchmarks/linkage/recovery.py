"""Recover exact keyed comparisons by restoring whole classes, with no partial queries."""

from itertools import combinations, product
from statistics import median

import numpy as np

from panels import NAMED, options, require, save
from plan_links import select
from summary import read
from reprocheck.link_bounds import check, endpoint


def small():
    count = 0
    for widths in product(range(4), repeat=5):
        feasible = [(k, sum(widths) - sum(t)) for k in range(6) for t in combinations(widths, k)]
        for target in range(sum(widths) + 1):
            chosen, remaining = select(widths, target)
            require(
                remaining <= target and len(chosen) == min(k for k, r in feasible if r <= target),
                "width oracle",
            )
            count += 1
    return count


def simulate(rows, order, target):
    lo, hi, keyed = rows.sum(axis=0).tolist()
    minima = lo + np.r_[0, (rows[order, 2] - rows[order, 0]).cumsum()]
    maxima = hi + np.r_[0, (rows[order, 2] - rows[order, 1]).cumsum()]
    require(
        bool(
            np.all(minima <= keyed)
            and np.all(maxima >= keyed)
            and minima[-1] == maxima[-1] == keyed
            and keyed != 0
        ),
        "reveal",
    )
    width = int(np.flatnonzero(maxima - minima <= target)[0])
    leader = int(np.flatnonzero((maxima < 0) | (minima > 0))[0])
    return width, leader


def study(args):
    x, y, bounds, scores = read(args)
    sets = [frozenset(map(int, np.flatnonzero(z))) for z in y]
    target = len([s for s in sets if s]) // 100
    ids = np.arange(1000)
    rng = np.random.default_rng(20261214)
    random_orders = [rng.permutation(ids) for _ in range(99)]
    cases = []
    for a, b in combinations(NAMED, 2):
        records = []
        for k in range(0, 50000, 50):
            block = [(int(x[i, a]), int(x[i, b]), sets[i]) for i in range(k, k + 50)]
            lo, hi = [check(block, endpoint(block, side), side) for side in (1, -1)]
            known = sum((u in s) - (v in s) for u, v, s in block)
            require(lo <= known <= hi, "masked block")
            records.append([lo, hi, known])
        rows = np.array(records)
        keyed = scores[a] - scores[b]
        require(rows.sum(axis=0).tolist() == [*bounds[a, b], keyed], "masked interval")
        width = rows[:, 1] - rows[:, 0]
        order = np.argsort(-width, kind="stable")
        sorted_cost = simulate(rows, order, target)
        choice, left = select(width.tolist(), target)
        require(choice == order[: sorted_cost[0]].tolist() and left <= target, "minimum cost")
        random = [simulate(rows, p, target) for p in random_orders]
        shuffled = [median(costs) for costs in zip(*random)]
        gain = rows[:, 2] - rows[:, 0] if keyed > 0 else rows[:, 1] - rows[:, 2]
        ideal = simulate(rows, np.argsort(-gain, kind="stable"), target)[1]
        original = simulate(rows, ids, target)
        require(ideal <= min([sorted_cost[1], original[1]] + [p[1] for p in random]), "oracle")
        case = {
            "pair": [a, b],
            "width_first": sorted_cost,
            "synset": original,
            "random_median": shuffled,
            "random": random,
            "oracle_sign": ideal,
        }
        print(a, b, sorted_cost, original, shuffled, ideal, flush=True)
        cases.append({**case, "blocks": records})
    return {
        "target": target,
        "pairs": cases,
        "below_half": sum(r["width_first"][0] < 500 for r in cases),
        "small_checks": small(),
    }


if __name__ == "__main__":
    parser = options()
    parser.add_argument("--create", action="store_true")
    args = parser.parse_args()
    save("recovery", study(args), args.create)
