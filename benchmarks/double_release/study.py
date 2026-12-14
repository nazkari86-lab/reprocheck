"""Audit two releases from the same hidden answer sheet. Keep exact integer outputs."""

import argparse
from hashlib import sha256
import json
from math import log2
from pathlib import Path
import sys
from time import perf_counter

from reprocheck.batch_order import rank
from reprocheck.key_radius import radius
from reprocheck.key_sets import Items
from reprocheck.order_overlap import count_orders
from reprocheck.public_review import require, encode

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "sealed_rank"))
from support import compute  # noqa: E402


def measure(name, row, out):
    print(name, flush=True)
    base, tables = row["panel"], row["tables"]
    n = len(base["rows"])
    m = len(base["models"])
    result = {k: v for k, v in row.items() if k not in ("panel", "reference")}
    result["bounds"] = {}
    for j, t in tables.items():
        raw = dict(base, fixed=t["fixed"])
        p = Items.parse(raw)
        require(p.totals(row["reference"]) == t["updated"], "hits")
        rr = compute(raw, t["order"])
        bound = radius(p, rr["center"], m)
        require((bound["lower"], bound["upper"]) == (rr["lower"], rr["upper"]), "radius")
        require(rank(p.totals(rr["center"]), m) == t["order"], "center order")
        result["bounds"][j] = dict(lower=bound["lower"], upper=bound["upper"], center=rr["center"])
    result["cuts"] = {}
    for k in [1, m]:
        views = dict(base)
        for label, t in tables.items():
            views[label] = dict(top=k, fixed=t["fixed"], order=rank(t["updated"], k))
        blob = encode(views)
        began = perf_counter()
        report = count_orders(views)
        elapsed = perf_counter() - began
        c = report["counts"]
        a, b, both = [int(c[x]["keys"]) for x in ("A", "B", "AB")]
        require(1 <= both <= min(a, b) <= max(a, b) <= 2**n, "nesting")
        for i, actual in enumerate(row["reference"]):
            hi = max(set(range(3)) - {base["rows"][i][1]})
            for side in (True, False):
                sizes = {
                    j: int(r["larger_class_keys"][i])
                    if side
                    else int(r["keys"]) - int(r["larger_class_keys"][i])
                    for j, r in c.items()
                }
                require(
                    int((actual == hi) == side) <= sizes["AB"] <= min(sizes["A"], sizes["B"]),
                    "support",
                )
        summary = {j: dict(keys=r["keys"], forced=len(r["forced"])) for j, r in c.items()}
        summary.update(
            inert=report["inert_rows"],
            states=report["states"],
            ends=report["end_states"],
            view_sha256=sha256(blob).hexdigest(),
            report_sha256=sha256(encode(report)).hexdigest(),
            extra_bits=round(log2(min(a, b) / both), 12),
            reduction=round((min(a, b) - both) / min(a, b), 12),
        )
        result["cuts"][str(k)] = summary
        if out:
            (out / (name + "-" + str(k) + ".json")).write_bytes(blob)
        print(
            k,
            "extra bits",
            summary["extra_bits"],
            "fraction removed",
            summary["reduction"],
            "seconds",
            round(elapsed, 2),
            flush=True,
        )
    return result


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("panels", type=Path)
    ap.add_argument("--export-views", type=Path)
    ap.add_argument("--create", action="store_true")
    args = ap.parse_args()
    if args.export_views:
        args.export_views.mkdir(parents=True, exist_ok=True)
    raw = args.panels.read_bytes()
    result = {
        "panel_file_sha256": sha256(raw).hexdigest(),
        "splits": {
            name: measure(name, row, args.export_views) for name, row in json.loads(raw).items()
        },
    }
    path = HERE / "results.json"
    data = (json.dumps(result, sort_keys=True, indent=2) + "\n").encode()
    if args.create:
        with path.open("xb") as f:
            f.write(data)
    require(path.read_bytes() == data, "result drift")
