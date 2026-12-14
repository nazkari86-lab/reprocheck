"""Run the frozen six-panel comparison and export examples."""

import argparse
import json
from pathlib import Path

from design import HERE, MODES, Items, options, solve, rank, encode, require
from reprocheck.repair_order import Repair
from reprocheck.key_sets import inspect_files


def independent_grades(p, key, k):
    cols = [
        sum(1 << i for i, pred in enumerate(p.predictions) if pred[j] != p.old[i])
        for j in range(len(p.names))
    ]
    truth = {
        (i, j): int(pred == key[i])
        for i, row in enumerate(p.predictions)
        for j, pred in enumerate(row)
        if pred != p.old[i]
    }
    return len(Repair(p.fixed, cols).minimum(truth, k))


def example(path, panel, key, k, cases):
    path.mkdir(parents=True, exist_ok=False)
    p = Items.parse(panel)
    for name, data in [("panel", panel), ("reference", {"labels": key})]:
        (path / (name + ".json")).write_bytes(encode(data))
    for mode in MODES:
        data = options(p, key, mode, cases[mode]["alternative"])
        f = path / (mode + ".json")
        f.write_bytes(encode(data))
        v = inspect_files(path / "panel.json", f, k, None)
        require(
            v["status"] == "certified" and len(v["fixed_keys"]) == cases[mode]["fixed"],
            "public file",
        )
        print("PIN", path.name, mode, v["sha256"], flush=True)


def run(folder):
    result = {}
    for name, r in json.loads((HERE / "panels.json").read_bytes()).items():
        key = r["reference"]
        p = Items.parse(r["panel"])
        require(p.totals(key) == r["hits"], "score totals")
        for k in [5, 1, 10]:
            tag = f"{name}-{k}"
            entry = {
                "order": rank(r["hits"], k),
                "original": rank(r["original"], k),
                "grades": independent_grades(p, key, k),
            }
            for mode in MODES:
                q = entry[mode] = solve(p, key, k, mode)
                print(
                    tag,
                    mode,
                    q["lower"],
                    q["fixed"],
                    "branches",
                    str(q["bound"]).count("split"),
                    flush=True,
                )
            result[tag] = entry
            if folder and k == 5:
                example(folder / name, r["panel"], key, k, entry)
    return result


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--create", action="store_true")
    ap.add_argument("--export", type=Path)
    opts = ap.parse_args()
    from fetch import digest

    blob = encode(run(opts.export))
    path = HERE / "results.json"
    if opts.create:
        with path.open("xb") as f:
            f.write(blob)
    require(
        path.read_bytes() == blob,
        "solver witness changed; use verify.py to check archived solutions independently",
    )
    print("MATCH results", digest(blob))
