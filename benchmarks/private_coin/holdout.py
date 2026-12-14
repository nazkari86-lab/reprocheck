"""Separate follow-up fold, both model pairs. No label acquisition in this module."""

import argparse
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import json

from predictions import HERE, TASKS, catalog, encode, freeze, need, read_task, sha

META = json.loads((HERE / "followup.json").read_bytes())
PAIRS = META["pairs"]


def views(folder, name, fetch=False):
    return {
        key: read_task(folder, name, fetch, 1, models, 2 * j)
        for j, (key, models) in enumerate(PAIRS.items())
    }


def acquire(folder, record):
    folder.mkdir(exist_ok=True, parents=True)
    catalog(folder)

    def one(name):
        return name, {key: value[0] for key, value in views(folder, name, True).items()}

    with ThreadPoolExecutor(max_workers=4) as pool:
        table = dict(pool.map(one, sorted(TASKS)))
    for key in PAIRS:
        missing = [name for name, meta in table.items() if "missing" in meta[key]]
        print(key, len(table) - len(missing), "missing", missing)
        need(len(table) - len(missing) >= 35, "fewer than 35 tasks")
    freeze("follow_inputs", table, record)


def forecast(folder, record):
    from forecast import rule, split

    table = json.loads((HERE / "follow_inputs.json").read_bytes())
    result = {
        "pairs": {k: {} for k in PAIRS},
        "rules": {str(q): [rule(d, q) for d in range(33)] for q in META["prior"]},
        "plan": sha((HERE / "followup.json").read_bytes()),
        "inputs": sha(encode(table)),
    }
    for name in sorted(TASKS):
        for key, (meta, vec) in views(folder, name).items():
            need(table[name][key] == meta, "input drift")
            if not vec:
                continue
            x, y = vec
            panels = []
            for ids, d in split(name, x, y):
                panel = dict(models=PAIRS[key], rows=[x[i] + y[i] for i in ids])
                panels.append([len(ids), d, sha(encode(panel)), None])
            result["pairs"][key][name] = dict(first=x, second=y, panels=panels)
    freeze("follow_forecast", result, record)


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("folder", type=Path)
    ap.add_argument("--record", action="store_true")
    ap.add_argument("--forecast", action="store_true")
    args = ap.parse_args()
    (forecast if args.forecast else acquire)(args.folder, args.record)
