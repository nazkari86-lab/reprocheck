"""Public ceiling for three-model panels, without test keys or aggregate scores."""

import argparse
from fractions import Fraction
import hashlib
import json
from pathlib import Path
import re
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
from verify import Q, load, need, prob, solve  # noqa: E402


def caps(panel, b):
    names, rows, ids = (panel[k] for k in ("models", "rows", "groups"))
    need(
        set(panel) == {"models", "rows", "groups"}
        and isinstance(names, list)
        and len(names) == 3
        and all(
            type(x) is str and re.fullmatch("[A-Za-z0-9][A-Za-z0-9_.-]{0,79}", x) for x in names
        )
        and len(set(names)) == 3,
        "expected three model names",
    )
    need(
        isinstance(rows, list)
        and 1 <= len(rows) <= 20000
        and all(
            type(r) is list and len(r) == 3 and all(type(x) is int and 0 <= x < 256 for x in r)
            for r in rows
        ),
        "rows",
    )
    need(
        type(ids) is list
        and len(ids) == len(rows)
        and all(type(x) is int and 0 <= x < 2**31 for x in ids)
        and 0 <= b <= len(set(ids)),
        "groups",
    )
    index = {g: i for i, g in enumerate(sorted(set(ids)))}
    groups = [index[g] for g in ids]
    output = {}
    for k, name in enumerate(names):
        hits = [[0] * 3 for _ in index]
        for g, row in zip(groups, rows, strict=True):
            for v in range(3):
                hits[g][v] += int(row[k] == row[v])
        w, p, r, *_ = solve(rows, groups, hits, b)
        need(w in (None, k), "self-key")
        output[name] = dict(cap=str(Fraction(p, Q)), percent=round(100 * p / Q, 8), max_radius=r)
    return output


def review():
    plan = load("protocol")
    tasks = load("forecast")["tasks"]
    print(
        "Half probability needs at least",
        next(i for i in range(107) if prob(i, 0) * 2 >= Q),
        "paid rows and",
        next(j for j in range(39) if prob(0, j) * 2 >= Q),
        "paid groups on the respective single-type paths",
    )
    for name, cols in plan["panels"].items():
        names = [plan["models"][i].split("_")[0] for i in cols]
        ceilings = {}
        for task, data in tasks.items():
            if data["missing"]:
                continue
            rows = [[row[i] for i in cols] for row in data["rows"]]
            order = sorted(
                range(len(rows)), key=lambda i: hashlib.sha256(f"rc53/{task}/{i}".encode()).digest()
            )
            groups = [0] * len(rows)
            for j, i in enumerate(order):
                groups[i] = j // 8
            table = caps(dict(models=names, rows=rows, groups=groups), 1)
            ceilings[task] = max(Fraction(v["cap"]) for v in table.values())
        print(
            name,
            "tasks",
            len(ceilings),
            "best attainable mean %",
            round(100 * float(sum(ceilings.values()) / len(ceilings)), 6),
        )
        for t in [Fraction(1, 100), Fraction(1, 2)]:
            print("below", t, sorted(k for k, x in ceilings.items() if x < t))


def unique(pairs):
    d = dict(pairs)
    need(len(pairs) == len(d), "duplicate field")
    return d


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--panel", type=Path)
    ap.add_argument("--corrections", type=int)
    args = ap.parse_args()
    if args.panel:
        with args.panel.open("rb") as f:
            raw = f.read(16000001)
        need(len(raw) <= 16000000, "size")
        data = json.loads(raw.decode(), object_pairs_hook=unique)
        need(type(data) is dict, "panel")
        b = 1 if args.corrections is None else args.corrections
        result = caps(data, b)
        canon = (json.dumps(data, separators=(",", ":"), sort_keys=True) + "\n").encode()
        print(
            json.dumps(
                dict(
                    panel_sha256=hashlib.sha256(canon).hexdigest(), corrections=b, ceilings=result
                ),
                indent=2,
            )
        )
    else:
        need(args.corrections is None, "benchmark budget fixed at one")
        review()
