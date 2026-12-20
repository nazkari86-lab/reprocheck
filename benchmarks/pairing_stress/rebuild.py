"""Rebuild per-class loss profiles and check a subset with a square solver."""

import csv
import io
import json
import os
import subprocess
import sys
from collections import Counter
from pathlib import Path
from tempfile import TemporaryDirectory

import numpy as np
from scipy.optimize import linear_sum_assignment

from reprocheck.link_stress import stress_csv

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT.parent / "linkage"))
from crosscheck import bits  # noqa: E402
from panels import HERE, PAIRS, ZERO, options, panels, require  # noqa: E402


def run(args):
    x, y, digests = panels(args)
    saved = json.loads((HERE / "results/endpoints.json").read_bytes())
    require(
        saved["sha256"] == digests and list(map(tuple, saved["pairs"])) == PAIRS, "input identity"
    )
    with TemporaryDirectory() as scratch:
        exe = Path(scratch) / "crosscheck"
        subprocess.run(
            [
                os.environ.get("CXX", "c++"),
                "-std=c++17",
                "-Wall",
                "-Wextra",
                "-O3",
                str(HERE / "crosscheck.cpp"),
                "-o",
                str(exe),
            ],
            check=True,
        )
        raw = subprocess.check_output([str(exe), "--blocks"], input=b"".join(bits(x, y)))
    scores = np.frombuffer(raw, dtype=np.uint8).reshape(1000, len(PAIRS), 2).astype(np.int16) - 50
    # The C++ loop interleaves each column's dummy comparison in lexicographic order.
    positions = {pair: i for i, pair in enumerate(sorted(PAIRS))}
    scores = scores[:, [positions[pair] for pair in PAIRS]]
    require(scores.sum(axis=0).tolist() == saved["bounds"], "aggregate bounds")
    results = dict(zip(PAIRS, scores.transpose(1, 0, 2), strict=True))
    pairs = [(0, 5), (0, 3), (58, 59)] + [(i, ZERO) for i in [0, 3, 5, 58, 59]]
    for k in range(1000):
        s = slice(k * 50, k * 50 + 50)
        for i, j in pairs:
            c = y[s][:, x[s, i]].astype(int) - y[s][:, x[s, j]].astype(int)
            both = [int(c[linear_sum_assignment(c, maximize=m)].sum()) for m in (False, True)]
            require(both == results[i, j][k].tolist(), f"square mismatch {i}, {j}, {k}")
    print("Square solver matched", len(pairs) * 1000, "class intervals")
    # Cross-check the production command on three full-size comparisons.
    for a, b in pairs[:3]:
        with TemporaryDirectory() as scratch:
            path = Path(scratch) / "inputs.csv"
            with path.open("w", newline="") as stream:
                rows = csv.writer(stream)
                rows.writerow(["block", "a", "b", "accepted"])
                for index, (u, v) in enumerate(x[:, [a, b]]):
                    labels = "|".join(map(str, np.flatnonzero(y[index]) + 1)) or "-"
                    rows.writerow([index // 50, int(u) + 1, int(v) + 1, labels])
            actual = stress_csv(path)
        require(actual["retained"] == 46837, "CLI denominator")
        one, two = results[a, ZERO], results[b, ZERO]
        observed = results[a, b]
        lo = observed[:, 0]
        hi = observed[:, 1]
        left = lo.sum() - np.r_[0, np.sort(lo - one[:, 0] + two[:, 1])[::-1].cumsum()]
        right = hi.sum() + np.r_[0, np.sort(one[:, 1] - two[:, 0] - hi)[::-1].cumsum()]
        require([point["min_gap"] for point in actual["curve"]] == left.tolist(), "CLI lower curve")
        require(
            [point["max_gap"] for point in actual["curve"]] == right.tolist(), "CLI upper curve"
        )
        print("All 1001 budgets matched", a + 1, b + 1, "first loss", actual["first_loss"])
    keep = {}
    for i in range(102):
        keep.setdefault(x[:, i].tobytes(), i)
    unique = set(keep.values())
    buf = io.StringIO()
    writer = csv.writer(buf, lineterminator="\n")
    writer.writerow(["column_A", "column_B", "deduplicated", "lower_losses", "upper_gains"])
    for (i, j), rec in results.items():
        if j >= 102:
            continue
        a, b = results[i, ZERO], results[j, ZERO]
        lower = rec[:, 0] - (a[:, 0] - b[:, 1])
        upper = (a[:, 1] - b[:, 0]) - rec[:, 1]
        require(lower.min() >= 0 and upper.min() >= 0, "non-nested")
        writer.writerow(
            [i + 1, j + 1, int(i in unique and j in unique), histogram(lower), histogram(upper)]
        )
    target = ROOT / "profiles.csv"
    if args.create and not target.exists():
        target.write_bytes(buf.getvalue().encode())
    require(target.read_bytes() == buf.getvalue().encode(), "profile mismatch")
    print("Matched all 5151 profiles")


def histogram(v):
    return " ".join(f"{k}:{n}" for k, n in sorted(Counter(v.tolist()).items(), reverse=True))


if __name__ == "__main__":
    parser = options()
    parser.add_argument("--create", action="store_true")
    run(parser.parse_args())
