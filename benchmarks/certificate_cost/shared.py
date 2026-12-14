"""Sandwich the size of one proof of 158 individual test decisions."""

import argparse
import hashlib
import json
from itertools import product
from pathlib import Path

import numpy as np
from scipy.stats import binom
from sources import ROOT, dump, inputs, require
from verify_offline import edges


def forced(x, y, p, q, want, need):
    """Do all completions in [x,p] by [y,q] give the target decision?"""
    if want:
        return x >= need[q] or y >= need[p]
    return p < need[y] and q < need[x]


def validate_small(need):
    checked = 0
    for p, q in product(range(12), repeat=2):
        for x, y in product(range(p + 1), range(q + 1)):
            for target in (True, False):
                brute = all(
                    (a >= need[b] or b >= need[a]) == target
                    for a in range(x, p + 1)
                    for b in range(y, q + 1)
                )
                require(forced(x, y, p, q, target, need) == brute, "completion rectangle")
                checked += 1
    return checked


def solve(matrix, flags, selected, need):
    # Use pure integer bitsets for the lower bound and a per-item update for the proof.
    indexes = np.array([(r[0], r[1]) for r in selected])
    left = matrix[:, indexes[:, 0]]
    right = matrix[:, indexes[:, 1]]
    only_a, only_b = left & ~right, right & ~left
    which = [
        only_a & ~flags[:, None],
        only_b & ~flags[:, None],
        only_a & flags[:, None],
        only_b & flags[:, None],
    ]
    size = len(flags)
    tuples = []
    groups = []
    codes = np.zeros_like(left, dtype=np.int8)
    for j in range(len(selected)):
        x, y, da, db = (int(g[:, j].sum()) for g in which)
        target = bool(selected[j][7])
        require(forced(x, y, x, y, target, need), "full test")
        tuples.append([x, y, x, y, target])
        for d, count in enumerate((x, y, da, db)):
            if not count:
                continue
            rows = which[d][:, j]
            codes[rows, j] = d + 1
            bits = int.from_bytes(np.packbits(rows, bitorder="little"), "little")

            def safe(h):
                limits = [x, y, x, y]
                limits[d] += h if d >= 2 else -h
                return forced(*limits, target, need)

            lo, hi = 0, count
            while lo < hi:
                mid = (lo + hi + 1) // 2
                if safe(mid):
                    lo = mid
                else:
                    hi = mid - 1
            require(safe(lo) and (lo == count or not safe(lo + 1)), "slack boundary")
            if lo < count:
                groups.append((bits, lo, j, d))
    covered = penalty = 0
    used = []
    while groups:
        best = max(groups, key=lambda g: (g[0] & ~covered).bit_count() - g[1])
        bits, slack, j, d = best
        new = (bits & ~covered).bit_count()
        if new <= slack:
            break
        covered |= bits
        penalty += slack
        used.append([j, d, new, slack])
    lower = covered.bit_count() - penalty
    bound = max(lower, max(r[9] for r in selected))
    obligations = np.count_nonzero(codes, axis=1)

    def proof(order):
        states = [v.copy() for v in tuples]
        required = np.ones(size, dtype=bool)
        for row in order:
            touched = []
            for j in np.flatnonzero(codes[row]):
                direction = int(codes[row, j]) - 1
                increment = 1 if direction >= 2 else -1
                v = states[j]
                v[direction] += increment
                touched.append((j, direction, increment))
                if not forced(*v, need):
                    for pair, index, change in touched:
                        states[pair][index] -= change
                    break
            else:
                required[row] = False

        # Rebuild from the realized mask using another calculation and SciPy.
        def reject(a, b):
            return 2 * binom.cdf(np.minimum(a, b), a + b, 0.5) <= 0.05

        a, b, c, d = (g[required, :].sum(axis=0) for g in which)
        p = only_a.sum(axis=0) - c
        q = only_b.sum(axis=0) - d
        low = reject(a, q) | reject(p, b)
        high = ((a > q) & reject(a, q)) | ((b > p) & reject(p, b))
        expected = np.array([r[7] for r in selected], dtype=bool)
        require(np.array_equal(low, expected) and np.array_equal(high, expected), "shared proof")
        require(int(required.sum()) >= bound, "inverted interval")
        return {
            "count": int(required.sum()),
            "sha256_mask": hashlib.sha256(required.astype(np.uint8).tobytes()).hexdigest(),
        }

    proofs = {"index": proof(range(size)), "fewest": proof(np.argsort(obligations, kind="stable"))}
    return {
        "proofs": proofs,
        "lower": bound,
        "upper": min(v["count"] for v in proofs.values()),
        "union": covered.bit_count(),
        "penalty": penalty,
        "groups": used,
        "largest_individual_minimum": max(r[9] for r in selected),
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--raw", type=Path, required=True)
    panels, rules, _ = inputs(parser.parse_args().raw)
    need = edges(10000)[1]
    print("PASS", validate_small(need), "small rectangles")
    report = {}
    for panel, matrix in panels.items():
        for rule, flags in rules.items():
            key = panel + "-" + rule
            pairs = json.loads((ROOT / "results" / (key + ".json")).read_text())
            selected = [pairs["values"][i] for i in pairs["ranked"][:158]]
            result = solve(matrix, flags, selected, need)
            report[key] = result
            print(key, result["lower"], result["upper"], len(result["groups"]), flush=True)
    dump("shared", report)
