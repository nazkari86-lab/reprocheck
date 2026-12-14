"""Stage A. Rebuild public multiclass decisions from byte ranges, without opening test keys."""

import argparse
import ast
from concurrent.futures import ThreadPoolExecutor
import csv
import hashlib
import json
import re
import struct
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(1, str(HERE.parent / "private_coin"))
from predictions import BASE, catalog, encode, get, need, sha  # noqa: E402

PLAN = json.loads((HERE / "protocol.json").read_bytes())
MODELS = PLAN["models"]


def save(name, obj, record):
    raw = encode(obj)
    path = HERE / (name + ".json")
    if record:
        with path.open("xb") as out:
            out.write(raw)
    need(raw == path.read_bytes(), name + " drift")
    print(name, sha(raw), flush=True)


def groups(name, rows, stress):
    def order(i):
        h = hashlib.sha256(f"rc53/{name}/{i}".encode()).digest()
        return (rows[i] if stress else [], h, i)

    ordered = sorted(range(len(rows)), key=order)
    ids = [0] * len(rows)
    for j, i in enumerate(ordered):
        ids[i] = j // 8
    return ids


def selection(folder):
    catalog(folder)
    tree = ast.parse((folder / "context_2023_08_21.py").read_bytes())
    active = ast.literal_eval(
        next(
            a.value
            for a in tree.body
            if isinstance(a, ast.Assign) and a.targets[0].id == "datasets"
        )
    )
    data = (folder / "task_metadata_244.csv").read_text()
    chosen = {
        r["name"]: [
            int(r["tid"]),
            int(r["did"]),
            int(float(r["NumberOfInstances"])),
            int(float(r["NumberOfClasses"])),
        ]
        for r in csv.DictReader(data.splitlines())
        if r["name"] in active
        and 3 <= float(r["NumberOfClasses"]) <= 50
        and 2900 <= float(r["NumberOfInstances"]) <= 100000
    }
    need(
        chosen == PLAN["tasks"] and all(re.fullmatch(r"[-a-zA-Z0-9_]+", k) for k in chosen),
        "catalog selection",
    )


def collect(folder, name, vectors=None):
    root = folder / name
    root.mkdir(exist_ok=True)
    url = BASE + "/" + name + "/0/"
    raw = get(url + "metadata.json", root / "metadata.json", 200000)
    meta = json.loads(raw)
    m, n, c = meta["pred_test_shape"]
    names = meta["models"]
    need(
        meta["dataset"] == name
        and meta["fold"] == 0
        and len(set(names)) == len(names) == m
        and 0 < n <= 50000
        and 2 <= c <= 50,
        "shape",
    )
    missing = [k for k in MODELS if k not in names]
    info = dict(metadata=sha(raw), n=n, classes=c, missing=missing)
    if missing:
        return info
    indices = [names.index(k) for k in MODELS]
    fmt = "<" + str(c) + {"float16": "e", "float32": "f"}[meta["dtype"]]
    width = struct.calcsize(fmt) * n
    tags, hashes, cols = [], [], []
    for idx in indices:
        file = root / f"m{idx}.bin"
        data = get(
            url + "pred-test.dat", file, width, (idx * width, (idx + 1) * width - 1, width * m)
        )
        need(len(data) == width, "length")
        tags.append(file.with_suffix(".etag").read_text())
        hashes.append(sha(data))
        probs = list(struct.iter_unpack(fmt, data))
        need(
            all(all(0 <= p <= 1 for p in row) and abs(sum(row) - 1) <= 0.005 for row in probs),
            f"invalid probabilities for {names[idx]}",
        )
        cols.append([row.index(max(row)) for row in probs])
        if vectors is not None:
            vectors.append(probs)
    need(len(set(tags)) == 1, "inconsistent object tags")
    return dict(
        **info, indices=indices, tag=tags[0], hashes=hashes, rows=list(zip(*cols, strict=True))
    )


def run(folder, record):
    folder.mkdir(parents=True, exist_ok=True)
    selection(folder)

    def one(name):
        try:
            return name, collect(folder, name)
        except Exception as exc:
            print("Failure", name, str(exc)[:220], flush=True)
            return name, None

    with ThreadPoolExecutor(max_workers=4) as pool:
        data = dict(pool.map(one, PLAN["tasks"]))
    need(all(data.values()), "incomplete retrieval")
    missing = {name: e["missing"] for name, e in data.items() if e["missing"]}
    print("All tasks", len(data), "missing models", missing)
    need(len(data) - len(missing) >= 30, "coverage")
    save("forecast", dict(protocol=sha((HERE / "protocol.json").read_bytes()), tasks=data), record)


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("folder", type=Path)
    ap.add_argument("--record", action="store_true")
    args = ap.parse_args()
    run(args.folder, args.record)
