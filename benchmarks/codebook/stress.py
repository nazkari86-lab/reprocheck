"""Apply the fixed protocol to new prediction panels. No fitting and no oracles."""

import argparse
import hashlib
import json
import sys
from itertools import combinations
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[1] / "src"))
sys.path.insert(0, str(HERE))
from sources import acquire, encode, require, result  # noqa: E402
from reprocheck.table_match import match, verify  # noqa: E402


def test_pair(a, b):
    left, right = a.T.tolist(), b.T.tolist()
    direct = np.array_equal(a, b)
    report, proof = match(left, right)
    if proof:
        assertions = verify(left, right, **proof)
        require(assertions["verified_cells"] == a.size, "incomplete verification")
        # Independent vectorized cross-check using counts of distinct code pairs.
        y = b[proof["rows"]][:, proof["columns"]]
        for u, v in zip(a.T, y.T):
            pairs = np.unique(u.astype(np.int64) * (1 << 32) + v)
            require(len(np.unique(u)) == len(pairs) == len(np.unique(v)), "not bijective")
        report["proof_sha256"] = hashlib.sha256(encode(proof)).hexdigest()
        report["recoded_column_count"] = len(report.pop("recoded_columns"))
    report["ordered_equality"] = direct
    report["same_histogram_multiset"] = report.get("reason") not in ("shape", "column_histograms")
    return report


def run(raw):
    records = acquire(raw, "protocol")
    panels = {}
    experiments = {}
    for i, filename in enumerate(records):
        name = filename.removesuffix("_predictions.npy")
        table = np.load(raw / filename, allow_pickle=False)
        require(table.dtype.kind in "iu" and 0 <= table.min() <= table.max() < 2**31 - 1, name)
        panels[name] = table
        rng = np.random.default_rng(6140 + i)
        n, m = table.shape
        altered = table[rng.permutation(n)][:, rng.permutation(m)]
        for col in altered.T:
            labels, inverse = np.unique(col, return_inverse=True)
            col[:] = rng.permutation(labels)[inverse]
        changed = altered.copy()
        changed[0, 0] = altered.max() + 1
        pair = {
            "shape": [n, m],
            "permuted": test_pair(table, altered),
            "one_cell": test_pair(table, changed),
        }
        choices = np.flatnonzero(altered[:, 0] != altered[0, 0])
        if len(choices):
            j = int(choices[0])
            altered[[0, j], 0] = altered[[j, 0], 0]
            pair["swap"] = test_pair(table, altered)
            pair["swap_row"] = j
        else:
            pair["swap"] = {"status": "unavailable"}
        experiments[name] = pair
        print(name, json.dumps(pair["permuted"]), pair["swap"]["status"], flush=True)
    natural = {
        a + " / " + b: test_pair(panels[a], panels[b])
        for a, b in combinations([k for k in panels if k.startswith("imagenet_v2")], 2)
    }
    return {
        "sources": records,
        "stress": experiments,
        "unmodified_pairs": natural,
        "primary_pass": all(v["permuted"]["status"] == "equivalent" for v in experiments.values()),
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--raw", type=Path, required=True)
    parser.add_argument("--create", action="store_true")
    args = parser.parse_args()
    result("stress", run(args.raw), args.create)
