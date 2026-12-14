"""Choose the next disputed grade with no access to future adjudications.

Pure Python 3.11+. Input is an explicit truth table of final decision vectors.
The unit of cost is a binary adjudication of one group.
"""

import argparse
import json
from collections import Counter
from pathlib import Path


def bits(x):
    while x:
        yield x & -x
        x &= x - 1


def subsets(x):
    y = x
    while True:
        yield y
        if not y:
            break
        y = (y - 1) & x


def plan(codes):
    size = len(codes)
    if not size or size > 1024 or size & (size - 1):
        raise ValueError("Expected a complete table of at most ten binary variables")
    full = size - 1
    # At a given vertex mark the coordinates with a different neighbouring output.
    effects = [sum(b for b in bits(full) if c != codes[i ^ b]) for i, c in enumerate(codes)]
    # free holds unqueried coordinates. value holds ones among the known bits.
    # Cells store total path length, worst depth of selected tree, query,
    # unconstrained minimax depth, and the support of the restricted function.
    cells = {(0, i): (0, 0, 0, 0, 0) for i in range(size)}
    fixed = [(0, ())]
    skip = [(0, ())]
    roots = []
    # Compute support by aggregating vertex sensitivities over each subcube.
    effect_union = {(0, i): e for i, e in enumerate(effects)}
    for free in range(1, size):
        coords = list(bits(free))
        step = coords[0]
        multiplicity = 1 << free.bit_count()
        active = 0
        relevant = Counter()
        for v in subsets(full ^ free):
            lower = free ^ step
            union = effect_union[lower, v] | effect_union[lower, v | step]
            effect_union[free, v] = union
            deps = union & free
            if not deps:
                cells[free, v] = (0, 0, 0, 0, 0)
                continue
            active += multiplicity
            choices = []
            minimax = size
            for b in bits(deps):
                relevant[b] += multiplicity
                left, right = cells[free ^ b, v], cells[free ^ b, v | b]
                choices.append((multiplicity + left[0] + right[0], b, 1 + max(left[1], right[1])))
                minimax = min(minimax, 1 + max(left[3], right[3]))
            cost, query, depth = min(choices)
            cells[free, v] = (cost, depth, query, minimax, deps)
            if free == full:
                roots = [b.bit_length() - 1 for c, b, _ in choices if c == cost]
        for strategy, skipping in ((fixed, False), (skip, True)):
            strategy.append(
                min(
                    (
                        (relevant[b] if skipping else active) + strategy[free ^ b][0],
                        (b,) + strategy[free ^ b][1],
                    )
                    for b in coords
                )
            )

    def check(order=None, skipping=False):
        hist = Counter()
        for assignment in range(size):
            free, value, count = full, 0, 0
            if order is None:
                while b := cells[free, value][2]:
                    free ^= b
                    value |= assignment & b
                    count += 1
            else:
                for b in order:
                    deps = cells[free, value][4]
                    if not deps:
                        break
                    if skipping and not deps & b:
                        continue
                    free ^= b
                    value |= assignment & b
                    count += 1
            if any(codes[value | v] != codes[assignment] for v in subsets(free)):
                raise ValueError("Ambiguous leaf")
            hist[count] += 1
        return {"sum": sum(k * v for k, v in hist.items()), "histogram": dict(hist)}

    chosen = check()
    cost, depth, _, minimax, _ = cells[full, 0]
    if chosen["sum"] != cost or max(chosen["histogram"]) != depth:
        raise ValueError("Tree replay mismatch")
    out = {"adaptive": chosen, "minimum_worst": minimax, "optimal_first": roots}
    for label, strategy in (("fixed", fixed), ("skip", skip)):
        target, order = strategy[full]
        result = check(order, label == "skip")
        if result["sum"] != target:
            raise ValueError("Fixed order replay mismatch")
        result["order"] = [b.bit_length() - 1 for b in order]
        out[label] = result
    if not cost <= skip[full][0] <= fixed[full][0]:
        raise ValueError("Inconsistent cost ordering")
    return out


def one_pair(codes, pos):
    # Remove irrelevant variables before planning. Replicate counts so that the
    # denominator for each comparison remains the full set of assignments.
    sizes = [
        b
        for b in bits(len(codes) - 1)
        if any((c ^ codes[v ^ b]) & (1 << pos) for v, c in enumerate(codes))
    ]
    reduced = []
    for v in range(1 << len(sizes)):
        original = sum(b for j, b in enumerate(sizes) if v & (1 << j))
        reduced.append((codes[original] >> pos) & 1)
    result = plan(reduced)
    factor = len(codes) // len(reduced)
    return {
        "column": pos,
        "relevant": len(sizes),
        "minimum_worst": result["minimum_worst"],
        "optimal_first": [sizes[i].bit_length() - 1 for i in result["optimal_first"]],
        **{k: result[k]["sum"] * factor for k in ("adaptive", "fixed", "skip")},
    }


def study(folder):
    tables = json.loads((folder / "clarifications.json").read_text())
    report = {}
    for mode in ("individual", "holm"):
        table = tables[mode]
        codes = table["difference_masks"]
        result = plan(codes)
        result["oracle_sum"] = sum(x.bit_count() for x in table["minimum_reveal_masks"])
        result["assignments"] = len(codes)
        result["shared_rule"] = {
            "different_between_endpoints": (codes[0] ^ codes[-1]).bit_count(),
            "changed_at_both_endpoints": (codes[0] & codes[-1]).bit_count(),
        }
        result["single"] = [one_pair(codes, j) for j in range(len(table["columns"]))]
        report[mode] = result
    return report


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--results", type=Path, default=Path(__file__).resolve().parent / "results")
    parser.add_argument(
        "--write", action="store_true", help="Create a new result without overwriting"
    )
    args = parser.parse_args()
    out = study(args.results)
    expected = args.results / "review.json"
    text = json.dumps(out, sort_keys=True, indent=2) + "\n"
    if args.write:
        with expected.open("x") as f:
            f.write(text)
    elif expected.read_text() != text:
        raise ValueError("Review plans differ")
    for mode, result in out.items():
        print(
            mode,
            "sum of questions over",
            result["assignments"],
            "cases",
            {key: result[key]["sum"] for key in ("adaptive", "skip", "fixed")},
            "minimum worst",
            result["minimum_worst"],
            "optimal first",
            result["optimal_first"],
        )
