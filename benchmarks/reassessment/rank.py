"""Freeze rankings based only on original labels and predictions."""

import argparse
import hashlib
import math
import sys
from itertools import combinations
from pathlib import Path

import numpy as np
from alignment import N, aligned
from fetch import HERE, check_result, encode, require
from scipy.stats import binom

sys.path.insert(0, str(HERE.parents[1] / "src"))
from reprocheck.public_review import thresholds
from reprocheck.rescore import Reassessment


def counts(scores):
    cols = [int.from_bytes(np.packbits(c).tobytes(), "big") for c in scores.T]
    return [((p & ~q).bit_count(), (q & ~p).bit_count()) for p, q in combinations(cols, 2)]


def decisions(pairs, engine):
    n = np.array([x + y for x, y in pairs])
    b = np.array([min(x, y) for x, y in pairs])
    p = np.minimum(1.0, 2 * binom.cdf(b, n, 0.5))
    reject = [min(x, y) <= engine.critical[x + y] for x, y in pairs]
    require(np.array_equal(reject, p <= 0.05), "threshold mismatch")
    return reject, p


def queues(pred, orig, engine):
    scores = pred == orig[:, None]
    different = [
        int(np.count_nonzero(a != b)) for a, b in combinations(np.ascontiguousarray(pred.T), 2)
    ]
    pairs = counts(scores)
    reject, p = decisions(pairs, engine)
    need, block = thresholds(N)
    methods = {k: [] for k in ("exclusion", "revision", "p", "log_p", "gap", "input")}
    for j, ((x, y), d) in enumerate(zip(pairs, different, strict=True)):
        a, b = max(x, y), min(x, y)
        deletion = a - need[b] + 1 if reject[j] else b - block[a] + 1 if block[a] else N + 1
        revision = engine.radius(a, b, d)
        methods["exclusion"].append(deletion)
        methods["revision"].append(revision if revision is not None else N + 1)
        methods["p"].append(abs(float(p[j]) - 0.05))
        methods["log_p"].append(
            abs(math.log(float(p[j])) - math.log(0.05)) if p[j] > 0 else math.inf
        )
        methods["gap"].append(a - b)
        methods["input"].append(j)
    ranks = {key: sorted(range(len(vals)), key=vals.__getitem__) for key, vals in methods.items()}
    return {
        "pairs": pairs,
        "reject": reject,
        "different": different,
        "rank": ranks,
        "accuracy": scores.sum(axis=0).tolist(),
    }


def freeze(raw, fetch=False, create=False):
    orig, panels, report = aligned(raw, fetch)
    engine = Reassessment(N)
    ranks = {name: queues(pred, orig, engine) for name, pred in panels.items()}
    report["panels"] = {}
    for name, record in ranks.items():
        report["panels"][name] = {
            "columns": panels[name].shape[1],
            "pairs": len(record["pairs"]),
            "original_rejections": sum(record["reject"]),
            "rank_hashes": {
                k: hashlib.sha256(encode(v)).hexdigest() for k, v in record["rank"].items()
            },
            "record_sha256": hashlib.sha256(encode(record)).hexdigest(),
        }
    check_result("rank", report, create)
    print("GATE", report["gate"]["passed"], "PANELS", list(panels))
    return engine, orig, panels, ranks


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--raw", type=Path, required=True)
    ap.add_argument("--fetch", action="store_true")
    ap.add_argument("--create", action="store_true")
    args = ap.parse_args()
    freeze(args.raw, args.fetch, args.create)
