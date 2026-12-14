"""Carry only subject and original key from the previously locked question index."""

import argparse
import hashlib
import json
import sys
from pathlib import Path
from itertools import combinations

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[1] / "src"))
from reprocheck.batch_order import Panel, assertions, build, extremes  # noqa: E402
from reprocheck.public_review import encode, require  # noqa: E402

LOCK = json.loads((HERE.parent / "key_audit/order.lock.json").read_bytes())
FIX = json.loads((HERE.parent / "review_risk/fixture.json").read_bytes())
SCENARIOS = {
    "primary": ("wrong_groundtruth", True),
    "broad": ("all_issues", True),
    "subject": ("wrong_groundtruth", False),
}
SIZES = (1, 5, 10, 20, 42)


def save(name, record, create):
    path = HERE / (name + ".json")
    blob = encode(record)
    if create and not path.exists():
        with path.open("xb") as f:
            f.write(blob)
    require(path.read_bytes() == blob, "mismatch " + name)
    print("MATCH", name, hashlib.sha256(blob).hexdigest(), flush=True)


def groups(cache):
    index = json.loads((cache / "index.json").read_bytes())
    stamp = hashlib.sha256(json.dumps(index, separators=(",", ":")).encode()).hexdigest()
    require(stamp == LOCK["index_sha256"] and len(index) == FIX["size"], "index hash")
    return [[subject, int(key)] for key, subject, _ in index]


def load(name):
    keys = json.loads((HERE / "groups.json").read_bytes())
    tag, fine = SCENARIOS[name]
    grouped = {}
    for i, (sub, k) in enumerate(keys):
        key = sub + ("-" + str(k) if fine else "")
        grouped[key] = grouped.get(key, 0) | (1 << i)
    names = sorted(grouped)
    masks = [grouped[s] for s in names]
    excluded = sum(1 << r for r in FIX["policies"][tag])
    cols = [int(s, 16) for s in FIX["columns"]]
    require(len(cols) == 42 and sum(m.bit_count() for m in masks) == 5653, "fixture")
    return Panel(cols, masks, [(m & excluded).bit_count() for m in masks]), excluded, names


def case(panel, excluded, k):
    ranking = panel.ranking(excluded, k)
    return ranking, build(
        panel, assertions(ranking, len(panel.columns), k), excluded, set(range(len(panel.batches)))
    )


def counts(panel, excluded):
    cases = {
        "strict_joint": 0,
        "strict_separate": 0,
        "both": 0,
        "tie_endpoint": 0,
        "always_tied": 0,
    }
    marginal = []
    for col in panel.columns:
        a = b = col.bit_count()
        for mask, k in zip(panel.batches, panel.counts):
            n = mask.bit_count()
            hits = (col & mask).bit_count()
            a -= min(k, hits)
            b -= max(0, k + hits - n)
        marginal.append((a, b))
    for i, j in combinations(range(len(panel.columns)), 2):
        left, right = panel.columns[i], panel.columns[j]
        actual = (left & ~excluded).bit_count() - (right & ~excluded).bit_count()
        lo = hi = left.bit_count() - right.bit_count()
        for mask, k in zip(panel.batches, panel.counts):
            a, b = extremes(
                (left & ~right & mask).bit_count(),
                (right & ~left & mask).bit_count(),
                mask.bit_count(),
                k,
            )
            lo -= b
            hi -= a
        low = marginal[i][0] - marginal[j][1]
        high = marginal[i][1] - marginal[j][0]
        require(low <= lo <= actual <= hi <= high, "nesting")
        cases["strict_separate"] += int(low > 0 or high < 0)
        name = (
            "strict_joint"
            if lo > 0 or hi < 0
            else "both"
            if lo < 0 < hi
            else "always_tied"
            if lo == hi
            else "tie_endpoint"
        )
        cases[name] += 1
    return cases


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--cache", type=Path, required=True)
    ap.add_argument("--create", action="store_true")
    args = ap.parse_args()
    save("groups", groups(args.cache), args.create)
