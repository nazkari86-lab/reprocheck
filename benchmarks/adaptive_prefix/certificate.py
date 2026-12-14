"""Emit only the chosen stopping lengths, in lexicographic full-order order."""

from panels import HERE, canonical, check
from pool_audit import expand
from reprocheck.stopping import channel, pooled
import argparse
import json


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--create", action="store_true")
    args = ap.parse_args()
    result = {}
    for name, counts in json.loads((HERE / "patterns.json").read_bytes()).items():
        rows, _, _ = expand(counts)
        events = channel(rows)
        curves = []
        for half in (False, True):
            solution = pooled(events, half)
            curves.append("".join(str(solution.route[o][0]) for o in sorted(events)))
        result[name] = curves
    path = HERE / "certificate.json"
    data = canonical(result)
    if args.create:
        with path.open("xb") as f:
            f.write(data)
    check(data == path.read_bytes(), "pool policy mismatch")
    print("MATCH", len(result), "panels")
