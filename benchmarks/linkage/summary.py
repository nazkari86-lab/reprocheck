"""Count what is identified. Every interval is for one pair only."""

import json
from collections import Counter
from itertools import combinations
from statistics import median

import numpy as np
from panels import HERE, LITERAL, NAMED, PAIRS, ZERO, options, panels, require, save


def strict(lo, hi):
    return lo > 0 or hi < 0


def describe(lo, hi):
    if strict(lo, hi):
        return "strict"
    if lo == hi:
        return "fixed_tie"
    return "both_signs" if lo < 0 < hi else "tie_endpoint"


def read(args):
    x, y, hashes = panels(args)
    data = json.loads((HERE / "results/endpoints.json").read_bytes())
    require(data["sha256"] == hashes and PAIRS == list(map(tuple, data["pairs"])), "identity")
    bounds = dict(zip(PAIRS, data["bounds"], strict=True))
    scores = y[np.arange(len(x))[:, None], x].sum(axis=0).tolist()
    return x, y, bounds, scores


def report(args):
    x, y, bounds, scores = read(args)
    names = [
        line.rsplit(",", 1)[0] for line in (args.raw / "overview.csv").read_text().splitlines()
    ]
    names[58] += " · ModelSelector"
    names += ["ResNet 50 · DS3Lab", "DINO", "ResNet50", "SimCLR", "ViT"]
    require(len(names) == ZERO, "names")

    def pair(i, j):
        if j < i:
            a, b = bounds[j, i]
            lo, hi = -b, -a
        else:
            lo, hi = bounds[i, j]
        a, b = bounds[i, ZERO]
        c, d = bounds[j, ZERO]
        nominal = scores[i] - scores[j]
        require(a - d <= lo <= nominal <= hi <= b - c, "incompatible intervals")
        return [i, j, nominal, lo, hi, a - d, b - c]

    def stats(rows):
        joint = Counter(describe(a, b) for _, _, _, a, b, _, _ in rows)
        separate = Counter(describe(c, d) for _, _, _, _, _, c, d in rows)
        gains = [x for x in rows if strict(*x[3:5]) and not strict(*x[5:])]
        require(len(gains) == joint["strict"] - separate["strict"], "monotonicity")
        return {
            "pairs": len(rows),
            "joint": dict(joint),
            "separate": dict(separate),
            "nominal_ties": sum(not t[2] for t in rows),
            "new_strict": len(gains),
            "median_width_joint": median(t[4] - t[3] for t in rows),
            "median_width_separate": median(t[6] - t[5] for t in rows),
        }

    all_rows = [pair(i, j) for i, j in combinations(range(102), 2)]
    first = {}
    for i in range(102):
        first.setdefault(x[:, i].tobytes(), i)
    dedup = [pair(i, j) for i, j in combinations(first.values(), 2)]
    literal = [pair(LITERAL, i) for i in range(102) if i != 58]
    amended = [pair(58, i) for i in range(102) if i != 58]
    named = [pair(i, j) for i, j in combinations(NAMED, 2)]
    gained = next((r for r in all_rows if strict(*r[3:5]) and not strict(*r[5:])), None)
    both = next((r for r in all_rows if r[3] < 0 < r[4] and r[2]), None)
    output = {
        "retained": int(np.count_nonzero(y.any(axis=1))),
        "models": names,
        "nominal_hits": scores[:-1],
        "all": stats(all_rows),
        "unique": stats(dedup),
        "literal59": stats(literal),
        "selector59": stats(amended),
        "named": named,
        "examples": {"version": pair(58, LITERAL), "gain": gained, "ambiguous": both},
        "single_bounds": [bounds[i, ZERO] for i in range(ZERO)],
        "new_strict_target": stats(all_rows)["new_strict"] > 0,
    }
    for key in ("all", "unique", "literal59", "selector59", "named", "examples"):
        print(key, output[key])
    return output


if __name__ == "__main__":
    parser = options()
    parser.add_argument("--create", action="store_true")
    args = parser.parse_args()
    save("summary", report(args), args.create)
