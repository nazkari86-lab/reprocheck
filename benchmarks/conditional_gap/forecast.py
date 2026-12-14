"""Construct public views without reading target values or reported metrics."""

from collections import defaultdict
from hashlib import sha256
from pathlib import Path
import argparse
import csv
import json

from acquire import HERE, PLAN, check, encode, pin
from reprocheck.conditional_gap import plan

PINS = json.loads((HERE / "inputs.json").read_bytes())


def records(folder, task, run, labels=False):
    raw = (folder / f"{run}.arff").read_bytes()
    check(sha256(raw).hexdigest() == PINS[str(run)]["sha256"], "source drift")
    head, rows = raw.decode("utf-8-sig").split("@data\n")
    fields = [r.split(maxsplit=2)[1:] for r in head.splitlines() if r.startswith("@attribute ")]
    check(
        [r[0] for r in fields[:3]] == ["repeat", "fold", "row_id"]
        and fields[-2][0] == "prediction"
        and fields[-1][0] == "correct"
        and fields[-2][1] == fields[-1][1],
        "columns",
    )
    values = fields[-2][1][1:-1].split(",")
    check(len(set(values)) == len(values) == 2, "binary class metadata")
    found = {}
    for r in csv.reader(rows.splitlines()):
        if not r:
            continue
        check(len(r) == len(fields) and r[0] == "0", "repeat or row size")
        fold, i = int(r[1]), int(r[2])
        check(0 <= fold < 10 and i not in found, "invalid fold or duplicate ID")
        value = r[-1] if labels else r[-2]
        check(value in values, "missing or invalid class " + str(run))
        found[i] = (fold, value)
    n = PLAN["tasks"][task][1]
    check(
        set(found) == set(range(n)) and len({x[0] for x in found.values()}) == 10,
        "missing ID or fold " + str(run),
    )
    return found, sorted(values)


def tables(folder):
    panels = {}
    for task, (_, n, first, second) in PLAN["tasks"].items():
        x, cls = records(folder, task, first)
        y, alt = records(folder, task, second)
        check(cls == alt, "class set")
        groups = defaultdict(lambda: [[], []])
        for i in range(n):
            f, a = x[i]
            check(f == y[i][0], "different folds " + task)
            b = y[i][1]
            groups[f][int(a != b)].append(i)
        for f, (same, diff) in sorted(groups.items()):

            def key(i):
                return sha256(f"rc49/{task}/{f}/{i}".encode()).digest(), i

            size = max(1, (len(diff) + 31) // 32)
            same.sort(key=key)
            diff.sort(key=key)
            for j in range(size):
                ids = same[j::size] + diff[j::size]
                preds = [str(cls.index(x[i][1])) + str(cls.index(y[i][1])) for i in ids]
                panels[f"{task}/{f}/{j}"] = dict(
                    ids=ids, rows=preds, blocks=size, d=len(diff[j::size])
                )
    check(sum(len(p["rows"]) for p in panels.values()) == 42465, "row total")
    return panels


def predict(panels):
    rules = {}
    for d in sorted({v["d"] for v in panels.values()}):
        for s in (0, 1, 2):
            r = plan(d, s)
            rules[f"{d}/{s}"] = {m: r.report(m) for m in r.choices}
    return dict(
        protocol=sha256((HERE / "protocol.json").read_bytes()).hexdigest(),
        inputs=sha256((HERE / "inputs.json").read_bytes()).hexdigest(),
        public=sha256(encode(panels)).hexdigest(),
        panels={k: [len(p["rows"]), p["d"], p["blocks"]] for k, p in panels.items()},
        rules=rules,
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("folder", type=Path)
    parser.add_argument("--create", action="store_true")
    args = parser.parse_args()
    views = tables(args.folder)
    print(len(views), "panels")
    pin("forecast", predict(views), args.create)
