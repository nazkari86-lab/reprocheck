"""Numerical countercheck of the reduction without identifying any symmetric keys."""

from fractions import Fraction
from itertools import product
import json
from math import prod
from pathlib import Path

import numpy as np
from scipy.optimize import linprog


def solve(d, rule):
    keys = list(product((0, 1), repeat=d))
    gaps = [abs(2 * sum(k) - d) for k in keys]
    rows = []
    bounds = []
    for i in range(d):
        known = [(-1, 0)] + [(j, s) for j in range(d) if j != i for s in (0, 1)]
        for j, s in known:
            free = [pos for pos in range(d) if pos not in (i, j)]
            for rates in product([1, 2], repeat=len(free)):
                weights = [
                    0
                    if j >= 0 and key[j] != s
                    else prod(p if key[pos] else 3 - p for pos, p in zip(free, rates, strict=True))
                    for key in keys
                ]
                for bit in (0, 1):
                    row = np.array(
                        [w * (4 if k[i] == bit else -5) for w, k in zip(weights, keys, strict=True)]
                    )
                    rows.extend([row, -row])
                    bounds.extend([0, 3 ** len(free)])
    A = np.array(rows)
    b = np.array(bounds)
    for mode in ("preserve", "unrestricted"):
        boxes = [
            (int(mode == "preserve" and g in rule["deterministic"]), int(g >= 2)) for g in gaps
        ]
        result = linprog(-np.ones(len(keys)) / len(keys), A, b, bounds=boxes, method="highs")
        v = float(Fraction(rule[mode]["fair_probability"]))
        if not result.success or abs(-result.fun - v) > 1e-9 or (A @ result.x - b).max() > 1e-9:
            raise ValueError("full LP mismatch")
        print("PASS", d, mode, len(keys), "keys", len(rows), "inequalities", v)


if __name__ == "__main__":
    table = json.loads((Path(__file__).parent / "forecast.json").read_bytes())["rules"]
    for size in (6, 7):
        solve(size, table[size])
