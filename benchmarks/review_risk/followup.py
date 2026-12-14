"""Deterministic follow-up, separate per unresolved pair, on the registered first draw."""

import hashlib
import json
import random
import sys
from pathlib import Path
from statistics import median

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT.parents[1] / "src"))
from reprocheck.review_risk import Evidence, certify, endpoints, mask, strength  # noqa: E402


def indices(bits):
    while bits:
        bit = bits & -bits
        yield bit.bit_length() - 1
        bits ^= bit


def order(x, y, a, b):
    """Only unreviewed disagreements x and y. a and b include retained reviews."""
    lead, trail = (x, y) if a >= b else (y, x)
    first, last = (lead, trail) if strength(a, b, 1) else (trail, lead)
    return list(indices(first)) + list(indices(last))


def stop(x, y, a, b, flags, ids):
    # Each prefix leaves a subset of the previous possible completions.
    def check(n):
        examined = mask(ids[:n])
        bad = examined & flags
        left = a - (x & bad).bit_count()
        right = b - (y & bad).bit_count()
        u, v = (x & ~examined).bit_count(), (y & ~examined).bit_count()
        lo, hi = endpoints(left, right, u, v, 1)
        return None if lo != hi else lo

    start, end = 0, len(ids)
    while start < end:
        mid = (start + end) // 2
        if check(mid) is None:
            start = mid + 1
        else:
            end = mid
    final = strength(a - (x & flags).bit_count(), b - (y & flags).bit_count(), 1)
    if check(start) != final or (start and check(start - 1) is not None):
        raise ValueError("invalid stopping boundary")
    return start


def run():
    data = json.loads((ROOT / "fixture.json").read_text())
    table = Evidence.from_columns([int(v, 16) for v in data["columns"]])
    flags = mask(data["policies"]["wrong_groundtruth"])
    sample = mask(random.Random(340000).sample(list(indices(table.eligible)), 283))
    reviewed = certify(table, table.eligible, 0, sample, flags & sample, joint=False)
    results = []
    for k, (left, right) in enumerate(table.sides):
        if reviewed.outcomes["individual"][k] is not None:
            continue
        x, y = left & ~sample, right & ~sample
        a, b = reviewed.counts[k]
        ids = order(x, y, a, b)
        original = strength(left.bit_count(), right.bit_count(), 1)
        final = strength((left & ~flags).bit_count(), (right & ~flags).bit_count(), 1)
        results.append(
            {
                "pair": k,
                "models": table.pairs[k],
                "original": original,
                "final": final,
                "all": len(ids),
                "targeted": stop(x, y, a, b, flags, ids),
                "index": stop(x, y, a, b, flags, list(indices(x | y))),
            }
        )
    measures = ("targeted", "index", "all")
    return {
        "cases": results,
        "changed": sum(r["original"] != r["final"] for r in results),
        "wins": sum(r["targeted"] < r["index"] for r in results),
        "ties": sum(r["targeted"] == r["index"] for r in results),
        "total": {m: sum(r[m] for r in results) for m in measures},
        "median": {m: median(r[m] for r in results) for m in measures},
    }


if __name__ == "__main__":
    result = run()
    blob = (json.dumps(result, sort_keys=True, separators=(",", ":")) + "\n").encode()
    path = ROOT / "followup.json"
    if not path.exists():
        with path.open("xb") as handle:
            handle.write(blob)
    if path.read_bytes() != blob:
        raise ValueError("follow-up mismatch")
    print("MATCH", path.name, hashlib.sha256(blob).hexdigest())
    cases = result.pop("cases")
    print(len(cases), result)
    for row in cases:
        if row["original"] != row["final"]:
            print(row)
