"""Locked public archive reader, with separate prediction and evaluation paths."""

from concurrent.futures import ThreadPoolExecutor
from hashlib import sha256
from pathlib import Path
import argparse
import csv
import json
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "adaptive_prefix"))
from fetch import directory, member, check  # noqa: E402

PLAN = json.loads((HERE / "protocol.json").read_bytes())


def encode(data):
    return (json.dumps(data, sort_keys=True, separators=(",", ":")) + "\n").encode()


def seal(name, data, create):
    raw = encode(data)
    f = HERE / (name + ".json")
    if create:
        with f.open("xb") as fp:
            fp.write(raw)
    check(f.read_bytes() == raw, "drift: " + name)
    print("MATCH", name, sha256(raw).hexdigest(), flush=True)


def acquire(folder, create):
    folder.mkdir(exist_ok=True, parents=True)
    toc = directory(folder)
    paths = [
        f"FullUnivariateResults/{m}/Predictions/{n}/testFold0.csv"
        for m in PLAN["models"]
        for n in PLAN["tasks"]
    ]
    with ThreadPoolExecutor(max_workers=3) as worker:
        pins = dict(worker.map(lambda path: member(folder, path, toc[path], limit=250000), paths))
    check(len(pins) == 88, "file count")
    seal("inputs", pins, create)


def digit(x, c):
    value = float(x)
    check(value in range(c), "source class range")
    return int(value)


def tables(folder, evaluate=False):
    pins = json.loads((HERE / "inputs.json").read_bytes())
    views = {}
    reference = {}
    for name, (n, c) in PLAN["tasks"].items():
        pred = []
        targets = []
        for model in PLAN["models"]:
            key = model + "." + name + ".csv"
            raw = (folder / key).read_bytes()
            check(sha256(raw).hexdigest() == pins[key], "source drift")
            r = list(csv.reader(raw.decode("utf-8-sig").splitlines()))
            rows = [z for z in r[3:] if z]
            check(len(rows) == n, "row count " + key)
            vector = [digit(z[1], c) for z in rows]
            pred.append([str(int(2 * v < c)) for v in vector])
            if evaluate:
                col = [digit(z[0], c) for z in rows]
                check(not targets or col == targets, "ordered labels " + key)
                targets = col
                hits = sum(y == x for y, x in zip(col, vector, strict=True))
                check(abs(float(r[2][0]) - hits / n) <= 1e-7, "source accuracy " + key)
        ids = sorted(range(n), key=lambda i: sha256(f"rc48/{name}/{i}".encode()).digest())
        size = (n + 31) // 32
        for j in range(size):
            panel = f"{name}/{j}"
            subset = ids[j::size]
            views[panel] = ["".join(v[i] for v in pred) for i in subset]
            if evaluate:
                reference[panel] = [str(int(2 * targets[i] < c)) for i in subset]
    check(len(views) == 940 and sum(map(len, views.values())) == 29782, "transfer panels")
    return views, reference


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("folder", type=Path)
    parser.add_argument("--create", action="store_true")
    args = parser.parse_args()
    acquire(args.folder, args.create)
