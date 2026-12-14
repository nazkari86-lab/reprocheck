"""Minimize an already collected audit without consulting the remaining flags."""

import argparse
import csv
import json
from pathlib import Path

from certificates import HERE, Panel, problem, save, load, require, certificate, inspect


def restrict(cols, n, k, trail):
    seen = sum(1 << i for i, flag in trail)
    drops = sum(1 << i for i, flag in trail if flag)
    p = Panel(cols, [], [])
    require(
        len(trail) == seen.bit_count() and not inspect(p, n, k, seen, drops).pending(), "bad inputs"
    )
    c = problem(p, n, drops, k)
    for gain in c.gain:
        for i in range(n):
            if not (seen >> i) & 1:
                gain[i] = 0
    return c, drops


def run(create, export):
    online = json.loads((HERE / "online.json").read_bytes())
    proof = {} if create else json.loads((HERE / "trimmed.json").read_bytes())
    result = {}
    if export:
        export.mkdir(exist_ok=False, parents=True)
    for key, case in online.items():
        group, policy, k = key.split("-")
        k = int(k)
        p, ids, truth, _ = load(group, policy)
        trace = case["paths"]["pivot"]
        trail = [(i, (truth >> i) & 1) for i in trace]
        c, drops = restrict(p.columns, len(ids), k, trail)
        if create:
            from optimize import individual

            record = individual(c, {"observed": trace})
            if certificate(c, record["tree"]) < len(record["opened"]):
                from private_min import build as tree

                record["tree"] = tree(c, len(record["opened"]))
            proof[key] = record
        r = proof[key]
        subset = set(r["opened"])
        keep = sum(1 << i for i in subset)
        require(
            subset <= set(trace) and c.valid(subset) and len(subset) == len(r["opened"]), "subset"
        )
        verified = inspect(Panel(p.columns, [], []), len(ids), k, keep, drops & keep)
        require(not verified.pending() and verified.groups == case["order"], "insufficient")
        low = certificate(c, r["tree"])
        require(low <= len(subset), "bound")
        result[key] = {"lower": low, "upper": len(subset), "steps": len(trace)}
        print(key, len(trace), low, len(subset), list(r["tree"]), flush=True)
        if export and policy == "unchanged" and k == 5:
            for label, seq in [
                ("steps", trail),
                ("proof", [(i, b) for i, b in trail if i in subset]),
                ("before", trail[:-1]),
            ]:
                with (export / f"{group}-{label}.csv").open("x", newline="") as f:
                    w = csv.writer(f, lineterminator="\n")
                    w.writerow(["item_id", "exclude"])
                    for i, b in seq:
                        w.writerow([ids[i], b])
            (export / f"{group}-weights.json").write_bytes((json.dumps(r["tree"]) + "\n").encode())
    save("trimmed", proof, create)
    save("costs", result, create)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--create", action="store_true")
    parser.add_argument("--export", type=Path)
    args = parser.parse_args()
    run(args.create, args.export)
