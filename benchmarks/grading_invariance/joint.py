"""Exploratory exact enumeration of a shared deterministic grading policy.

Use all complete discovery systems. Every disputed (item,answer) group
gets the same binary score for every system. The original table is also
tested separately. One family contains all eligible comparisons at once.
"""

import argparse
import json
from collections import Counter
from fractions import Fraction
from functools import lru_cache
from itertools import combinations
from math import comb
from pathlib import Path

import numpy as np
import pyarrow.parquet as pq

from acquire import verify
from reprocheck.grading import GradingAudit

LEVEL = Fraction(1, 20)


@lru_cache(None)
def direct(x, y):
    n = x + y
    return min(Fraction(1), Fraction(2 * sum(comb(n, k) for k in range(min(x, y) + 1)), 1 << n))


def holm(p_values):
    m = len(p_values)
    selected = set()
    for rank, index in enumerate(sorted(range(m), key=p_values.__getitem__)):
        if p_values[index] * (m - rank) > LEVEL:
            break
        selected.add(index)
    return selected


def clarification(matrix, original):
    """Smallest subset of disputed group grades fixing a whole decision vector."""
    n, m = matrix.shape
    assert n == 1024
    changed = matrix != np.asarray(original)
    columns = np.flatnonzero(changed.any(axis=0))
    codes = [sum(int(row[j]) << k for k, j in enumerate(columns)) for row in changed]
    certs = [None] * n
    # For each candidate reveal mask classify compatible assignments by
    # projection. A uniform class has exactly one vector of pair decisions.
    for mask in sorted(range(n), key=lambda v: (v.bit_count(), v)):
        classes = {}
        for i, code in enumerate(codes):
            projection = i & mask
            if classes.setdefault(projection, code) != code:
                classes[projection] = -1
        for i in range(n):
            if certs[i] is None and classes[i & mask] != -1:
                certs[i] = mask
        if None not in certs:
            break
    assert all(c is not None for c in certs)
    for v, mask in enumerate(certs):
        assert all(c == codes[v] or (i ^ v) & mask for i, c in enumerate(codes))
    # Independent exhaustive subset test for both reference choices.
    for v in (0, n - 1):
        differences = [i ^ v for i, c in enumerate(codes) if c != codes[v]]
        best = min(s.bit_count() for s in range(n) if all(s & d for d in differences))
        assert certs[v].bit_count() == best
    return {
        "columns": columns.tolist(),
        "difference_masks": codes,
        "minimum_reveal_masks": certs,
        "patterns": len(set(codes)),
        "all_zero_queries": certs[0].bit_count(),
        "all_one_queries": certs[-1].bit_count(),
        "query_costs": dict(Counter(m.bit_count() for m in certs)),
    }


def run(raw):
    fields = ["item_id", "model_id", "cleaned_response", "label", "score"]
    g = GradingAudit()
    for r in pq.read_table(raw / "discovery.parquet", columns=fields).to_pylist():
        g.add(r["item_id"], r["model_id"], r["cleaned_response"], int(r["score"]), r["label"])
    systems = sorted(m for m, v in g.by_model.items() if v.keys() == g.items)
    comparisons = list(combinations(systems, 2))
    groups = sorted(k for k, v in g.counts.items() if min(v) > 0)
    # This dataset has exactly one disputed group for each affected item.
    assert len(groups) == len({k[0] for k in groups}) == 10
    assert len(comparisons) == 1326
    assignment = np.arange(1 << len(groups), dtype=np.int32)
    decisions = np.zeros((len(assignment), len(comparisons)), dtype=np.int32)
    affected = {i for i, _ in groups}
    policy = {}
    for model in systems:
        answers = g.by_model[model]
        policy[model] = np.column_stack(
            [
                ((assignment >> j) & 1)
                if answers[item][0] == ans
                else np.full(len(assignment), answers[item][1], dtype=np.int32)
                for j, (item, ans) in enumerate(groups)
            ]
        )
    costs = [
        sum(g.counts[key][1 - ((v >> j) & 1)] for j, key in enumerate(groups))
        for v in range(len(assignment))
    ]
    assert costs.count(min(costs)) == 1 and min(costs) == g.summary()["minimum_score_edits"]
    cheapest = costs.index(min(costs))
    ids = {}
    observed = []
    observed_reject = []
    result = []
    numeric = {k for k in g.numeric}
    for index, (a, b) in enumerate(comparisons):
        left, right = g.by_model[a], g.by_model[b]
        # Enumerate the full table by adding fixed counts to the changing items.
        base = Counter((left[i][1], right[i][1]) for i in g.items - affected)
        varying = policy[a] - policy[b]
        x = np.count_nonzero(varying == 1, axis=1) + base[1, 0]
        y = np.count_nonzero(varying == -1, axis=1) + base[0, 1]
        gap = x - y
        pairs = np.column_stack([x, y])
        unique, inv = np.unique(pairs, axis=0, return_inverse=True)
        probs = [direct(int(i), int(j)) for i, j in unique]
        keys = [ids.setdefault(p, len(ids)) for p in probs]
        decisions[:, index] = np.asarray(keys)[inv.ravel()]
        original = Counter((left[i][1], right[i][1]) for i in g.items)
        ox, oy = original[1, 0], original[0, 1]
        p = direct(ox, oy)
        observed.append(p)
        observed_reject.append(p <= LEVEL)
        audit = g.compare(a, b)
        assert audit["observed"]["p"] == float(p)
        bounds = audit["consistent"]
        assert bounds["correct_count_difference"] == [int(gap.min()), int(gap.max())]
        assert bounds["p_min"] == float(min(probs)) and bounds["p_max"] == float(max(probs))
        assert bounds["decision"] == (
            "reject" if max(probs) <= LEVEL else "retain" if min(probs) > LEVEL else "undetermined"
        )
        for key, v in (
            ("fewest_edits", cheapest),
            ("accept_integer_equivalents", len(assignment) - 1),
        ):
            expected = direct(int(x[v]), int(y[v]))
            if key == "fewest_edits":
                assert audit[key]["p_min"] == audit[key]["p_max"] == float(expected)
            else:
                assert audit[key]["p"] == float(expected)
        result.append(
            {
                "models": [a, b],
                "observed_p": float(p),
                "observed_gap": ox - oy,
                "possible_gap": [int(gap.min()), int(gap.max())],
                "possible_p": [float(min(probs)), float(max(probs))],
                "p_extreme_assignments": [
                    int(np.where(decisions[:, index] == ids[min(probs)])[0][0]),
                    int(np.where(decisions[:, index] == ids[max(probs)])[0][0]),
                ],
                "bidirectional": bool(gap.min() < 0 and gap.max() > 0),
                "observed_gap_in_range": bool(gap.min() <= ox - oy <= gap.max()),
            }
        )
    # Exact rational ordering and Holm comparisons. At every rank, encode
    # how many remaining hypotheses allow this p. Avoid floating point cuts.
    probabilities = list(ids)
    rank = np.asarray([ids[p] for p in sorted(probabilities)], dtype=np.int32)
    ranks = np.empty_like(rank)
    ranks[rank] = np.arange(len(rank))
    order = np.argsort(ranks[decisions], axis=1, kind="stable")
    m = len(comparisons)
    allowed = np.array([min(m, LEVEL // p) for p in probabilities], dtype=np.int32)
    reject = allowed[decisions] >= 1
    passes = np.take_along_axis(allowed[decisions], order, axis=1) >= np.arange(m, 0, -1)
    adjusted = np.zeros_like(reject)
    np.put_along_axis(adjusted, order, np.logical_and.accumulate(passes, axis=1), axis=1)
    for v in (0, 1, 13, 240, len(assignment) - 1):
        assert set(np.flatnonzero(adjusted[v])) == holm([probabilities[k] for k in decisions[v]])
    original_adj = holm(observed)
    for idx, row in enumerate(result):
        row["observed_holm"] = idx in original_adj
        row["rejecting_assignments"] = int(reject[:, idx].sum())
        row["holm_rejecting_assignments"] = int(adjusted[:, idx].sum())

    def summary(matrix, original):
        any_yes = matrix.any(axis=0)
        all_yes = matrix.all(axis=0)
        diff = matrix != np.array(original)
        flips = diff.sum(axis=1)
        return {
            "original_rejections": sum(original),
            "always_reject": int(all_yes.sum()),
            "never_reject": int((~any_yes).sum()),
            "depends_on_grades": int((any_yes & ~all_yes).sum()),
            "original_impossible": int(diff.all(axis=0).sum()),
            "minimum_edit_flips": int(flips[cheapest]),
            "integer_equivalence_flips": int(flips[-1]),
            "smallest_total_flips": int(flips.min()),
            "largest_total_flips": int(flips.max()),
            "least_change_assignment": int(flips.argmin()),
            "most_change_assignment": int(flips.argmax()),
        }

    table = {
        "individual": clarification(reject, observed_reject),
        "holm": clarification(adjusted, [j in original_adj for j in range(m)]),
    }
    return (
        {
            "systems": len(systems),
            "pairs": m,
            "assignments": len(assignment),
            "groups": [
                {"bit": i, "item": k[0], "answer": k[1], "votes": g.counts[k]}
                for i, k in enumerate(groups)
            ],
            "cheapest": cheapest,
            "fewest_edits": min(costs),
            "accept_integers_edits": len(numeric),
            "bidirectional_pairs": sum(t["bidirectional"] for t in result),
            "gap_outside_range": sum(not t["observed_gap_in_range"] for t in result),
            "individual": summary(reject, observed_reject),
            "holm": summary(adjusted, [j in original_adj for j in range(m)]),
        },
        result,
        table,
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--raw", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    if not __debug__:
        raise ValueError("enable assertions")
    verify(args.raw)
    summary, pairs, table = run(args.raw)
    print({k: v for k, v in summary.items() if k != "groups"})
    args.output.mkdir(parents=True, exist_ok=True)
    (args.output / "clarifications.json").write_text(
        json.dumps(table, sort_keys=True, separators=(",", ":")) + "\n"
    )
    print(
        {
            k: [v["patterns"], v["all_zero_queries"], v["all_one_queries"], v["query_costs"]]
            for k, v in table.items()
        }
    )
    (args.output / "joint.json").write_text(json.dumps(summary, sort_keys=True, indent=2) + "\n")
    (args.output / "joint-pairs.json").write_text(
        json.dumps(pairs, sort_keys=True, separators=(",", ":")) + "\n"
    )
