"""Verify every certificate length using a binomial quantile and all neutral counts."""

import argparse
import csv
import hashlib
import json
from itertools import combinations
from pathlib import Path

import numpy as np
from alignment import N, aligned
from fetch import RESULTS, encode, require
from scipy.stats import binom


def verify(raw, export=None):
    orig, panels, _ = aligned(raw)
    from fetch import acquire

    acquire(raw, revised=True)
    labels = json.loads((raw / "real.json").read_bytes())
    # The exact boundary cannot equal .025 for a binomial with p=1/2.
    # SciPy's first quantile attaining that CDF is the first safe minority.
    safe = binom.ppf(0.025, np.arange(N + 1), 0.5).astype(np.int64)
    verdict = json.loads((RESULTS / "summary.json").read_bytes())
    total = 0
    for name, p in panels.items():
        accepted = np.zeros((N, 1001), bool)
        for i, row in enumerate(labels):
            accepted[i, row] = True
        s = accepted[np.arange(N)[:, None], p]
        pred = np.ascontiguousarray(p.T)
        scored = np.ascontiguousarray(s.T)
        sizes = []
        for i, j in combinations(range(len(pred)), 2):
            a = int((scored[i] & ~scored[j]).sum())
            b = int((scored[j] & ~scored[i]).sum())
            hi, lo = max(a, b), min(a, b)
            d = int((pred[i] != pred[j]).sum())
            # Enumerate every possible number of revealed neutral rows t.
            # In the two extremal completions D-t rows are discordant.
            t = np.arange(d - a - b + 1)
            if lo < safe[a + b]:
                need = d - t - safe[d - t] + 1
                values = (t + need)[need <= hi]
            else:
                each = safe[d - t]
                values = (t + 2 * each)[each <= lo]
            sizes.append(int(values.min()))
        reference = verdict["panels"][name]["full"]["minimum"]
        require(hashlib.sha256(encode(sizes)).hexdigest() == reference["sha256"], "length mismatch")
        print("PASS", name, len(sizes), "certificate sizes, median", np.median(sizes))
        total += len(sizes)
        if name == "named" and export:
            with export.open("x", newline="") as f:
                rows = csv.writer(f)
                rows.writerow(["item_id", "left", "right", "original", "accepted"])
                for i, row in enumerate(labels):
                    rows.writerow(
                        [f"v{i + 1}", p[i, 0], p[i, 1], orig[i], json.dumps(list(map(str, row)))]
                    )
            print("NAMED first pair", sizes[0])
    print("PASS", total, "full-policy lengths checked")


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--raw", type=Path, required=True)
    ap.add_argument("--csv", type=Path)
    args = ap.parse_args()
    verify(args.raw, args.csv)
