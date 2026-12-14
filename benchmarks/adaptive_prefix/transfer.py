"""Fresh tasks and model columns for a pre-specified one-versus-rest transfer."""

from concurrent.futures import ThreadPoolExecutor
from hashlib import sha256
from pathlib import Path
import argparse
import csv
import json

from fetch import directory, member
from panels import HERE, check, canonical
from reprocheck.stopping import channel, policies, pooled

TR = json.loads((HERE / "transfer.json").read_bytes())


def seal(name, data, create):
    raw = canonical(data)
    f = HERE / ("transfer-" + name + ".json")
    if create:
        with f.open("xb") as fp:
            fp.write(raw)
    check(f.read_bytes() == raw, "drift: " + name)
    print("MATCH", name, sha256(raw).hexdigest(), flush=True)


def acquire(folder, create):
    folder.mkdir(exist_ok=True, parents=True)
    toc = directory(folder)
    names = [
        f"FullUnivariateResults/{m}/Predictions/{n}/testFold0.csv"
        for m in TR["models"]
        for n in TR["tasks"]
    ]
    with ThreadPoolExecutor(max_workers=3) as worker:
        pins = dict(worker.map(lambda path: member(folder, path, toc[path], limit=250000), names))
    check(len(pins) == 48, "file count")
    seal("inputs", pins, create)


def digit(x):
    value = float(x)
    check(value in (0, 1, 2), "source class range")
    return int(value)


def tables(folder, evaluate=False):
    pins = json.loads((HERE / "transfer-inputs.json").read_bytes())
    views = {}
    reference = {}
    for name, n in TR["tasks"].items():
        pred = []
        targets = []
        for model in TR["models"]:
            key = model + "." + name + ".csv"
            raw = (folder / key).read_bytes()
            check(sha256(raw).hexdigest() == pins[key], "source drift")
            r = list(csv.reader(raw.decode("utf-8-sig").splitlines()))
            rows = [z for z in r[3:] if z]
            check(len(rows) == n, "row count " + key)
            vector = [digit(z[1]) for z in rows]
            pred.append([str(int(v == 0)) for v in vector])
            if evaluate:
                col = [digit(z[0]) for z in rows]
                check(set(col) == {0, 1, 2}, "missing test class " + key)
                check(not targets or col == targets, "ordered labels " + key)
                targets = col
                hits = sum(y == x for y, x in zip(col, vector, strict=True))
                check(abs(float(r[2][0]) - hits / n) <= 1e-7, "three-class accuracy " + key)
        ids = sorted(range(n), key=lambda i: sha256(f"rc47/{name}/{i}".encode()).digest())
        size = (n + 31) // 32
        for j in range(size):
            panel = f"{name}/{j}"
            subset = ids[j::size]
            views[panel] = ["".join(v[i] for v in pred) for i in subset]
            if evaluate:
                reference[panel] = [str(int(targets[i] == 0)) for i in subset]
    check(len(views) == 480 and sum(map(len, views.values())) == 15229, "transfer panels")
    return views, reference


def decision(rows):
    events = channel(rows)
    plans = policies(events, False)
    plans["pool"] = pooled(events, False)
    digest = sha256(canonical(sorted(events.items())))
    for p, plan in plans.items():
        digest.update(
            canonical(
                [
                    p,
                    sorted(plan.route.items()),
                    sorted(plan.groups.items()),
                    sorted(plan.failed.items()),
                ]
            )
        )
    return digest.hexdigest(), plans


def freeze(folder, create):
    views, labels = tables(folder)
    check(not labels, "unexpected answers")
    seal(
        "forecast",
        dict(
            protocol=sha256((HERE / "transfer.json").read_bytes()).hexdigest(),
            public=sha256(canonical(views)).hexdigest(),
            decisions={n: decision(v)[0] for n, v in views.items()},
        ),
        create,
    )


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("folder", type=Path)
    ap.add_argument("--fetch", action="store_true")
    ap.add_argument("--create", action="store_true")
    args = ap.parse_args()
    if args.fetch:
        acquire(args.folder, args.create)
    freeze(args.folder, args.create)
