"""Measure minimum disclosure, superiority to two baselines, and public bounds."""

import argparse
import csv
import json
from hashlib import sha256
from pathlib import Path
from statistics import median

from inputs import ROOT, require, save, unpack
from reprocheck.batch_order import rank
from reprocheck.public_review import indices
from reprocheck.repair_order import repair, write_updates


def top_first(panel, truth, order):
    prefix = {j for group in order for j in group}
    score = panel.intervals(truth)[0][order[-1][0]]
    required = [max(0, x - score + 1) for x in panel.intervals({})[1]]
    out = {}
    for (i, j), bit in sorted(truth.items()):
        if j in prefix:
            out[i, j] = bit
        elif bit == 0 and required[j]:
            out[i, j] = bit
            required[j] -= 1
    return out


def random_cost(panel, truth, k, seed):
    cells = sorted(truth, key=lambda key: sha256(f"{seed}/{key[0]}/{key[1]}".encode()).digest())

    def determined(t):
        return panel.audit({c: truth[c] for c in cells[:t]}, k)["certified"] is not None

    a, b = -1, len(cells)
    while b - a > 1:
        m = (a + b) // 2
        if determined(m):
            b = m
        else:
            a = m
    require(determined(b) and (not b or not determined(b - 1)), "stopping")
    return b


def evaluate(f, k):
    p, truth = unpack(f)
    before = [int(x, 16) for x in f["columns"]]
    dropped = int(f["dropped"], 16)
    counts = {
        "original": [c.bit_count() for c in before],
        "old_keys": [(c & ~dropped).bit_count() for c in before],
        "remove_edits": p.fixed,
        "corrected": p.intervals(truth)[0],
    }
    order = {name: rank(vals, k) for name, vals in counts.items()}
    target = order["corrected"]
    proof = p.minimum(truth, k)
    first = top_first(p, truth, target)
    require(p.audit(first, k)["certified"] == target, "prefix first")
    for c in proof:
        reduced = proof.copy()
        del reduced[c]
        require(p.audit(reduced, k)["certified"] is None, "redundant grade")
    random = [random_cost(p, truth, k, seed) for seed in range(32)]
    state = p.audit(proof, k)
    require(state["lower_bound"] <= len(proof) <= min(min(random), len(first)), "costs")
    return {
        "hits": counts,
        "order": order,
        "all": len(truth),
        "new_hits": sum(truth.values()),
        "minimum": len(proof),
        "public": state["lower_bound"],
        "first": len(first),
        "random": random,
        "median": median(random),
        "proof": [[i, j, bit] for (i, j), bit in proof.items()],
    }


def export(name, f, result, dest):
    dest.mkdir(parents=True, exist_ok=True)
    ids = list(map(str, f["ids"]))
    models = f["models"]
    scores = dest / f"{name}.csv"
    changes = dest / f"{name}-edits.csv"
    private = dest / f"{name}-full.csv"
    public = dest / f"{name}-proof.csv"
    cols = [int(c, 16) for c in f["columns"]]
    with scores.open("x", newline="") as fh:
        w = csv.writer(fh, lineterminator="\n")
        w.writerow(["item_id", "batch", *models])
        for i, key in enumerate(ids):
            w.writerow([key, "single", *[(c >> i) & 1 for c in cols]])
    with changes.open("x", newline="") as fh:
        w = csv.writer(fh, lineterminator="\n")
        w.writerow(["item_id", "action"])
        for attr, action in [("dropped", "drop"), ("replaced", "replace")]:
            for i in indices(int(f[attr], 16)):
                w.writerow([ids[i], action])
    with private.open("xb") as fh:
        fh.write(write_updates(ids, models, unpack(f)[1]))
    issued = repair(scores, changes, private, 5, public, None)
    pin = issued["published"]["sha256"]
    read = repair(scores, changes, public, 5, None, pin)
    require(
        issued["certified_order"] == read["certified_order"]
        and read["disclosed"] == result["minimum"],
        "CLI",
    )
    print("PIN", name, pin)


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--create", action="store_true")
    ap.add_argument("--export", type=Path)
    args = ap.parse_args()
    rows = {}
    for name, f in json.loads((ROOT / "fixtures.json").read_bytes()).items():
        for k in [5, 1, 10]:
            key = f"{name}-{k}"
            r = rows[key] = evaluate(f, k)
            print(
                key,
                *(r[s] for s in ["all", "new_hits", "minimum", "public", "first", "median"]),
                r["order"]["corrected"],
                flush=True,
            )
            if args.export and k == 5 and "-" not in name:
                export(name, f, r, args.export)
    save("report", rows, args.create)
