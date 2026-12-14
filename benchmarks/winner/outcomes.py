"""Stage B. Reconstruct sufficient statistics under two synthetic public partitions."""

import argparse
from concurrent.futures import ThreadPoolExecutor
from fractions import Fraction
from io import BytesIO, StringIO
import csv
import json
from pathlib import Path
from zipfile import ZipFile

from inputs import BASE, HERE, PLAN, encode, get, groups, need, save, sha

LOCK = "8d7f4d3e0c48d464b8f493b437a09180ca50e9cff0850125d21e9b65dd7cd26d"


def answers(folder, name, item):
    raw = get(BASE + "/" + name + "/0/label-test.csv.zip", folder / (name + ".zip"), 500000)
    with ZipFile(BytesIO(raw)) as z:
        entries = z.infolist()
        need(len(entries) == 1 and entries[0].file_size < 1000000, "zip size")
        content = z.read(entries[0])
    header, *rows = csv.reader(StringIO(content.decode("utf-8-sig")))
    n = item["n"]
    need(len(header) == 2 and len(rows) == n and all(len(r) == 2 for r in rows), "row count")
    ids, labels = zip(*rows, strict=True)
    need(len(set(ids)) == n and all(i.strip() for i in ids), "row IDs")
    values = list(map(Fraction, labels))
    need(all(x.denominator == 1 and 0 <= x < item["classes"] for x in values), "class index")
    return list(map(int, values)), dict(
        archive=sha(raw), csv=sha(content), indices=sha(encode(ids))
    )


def panel(item, cols):
    return [[row[i] for i in cols] for row in item["rows"]]


def run(folder, record):
    forecast = (HERE / "forecast.json").read_bytes()
    need(sha(forecast) == LOCK, "unlocked inputs")
    tasks = json.loads(forecast)["tasks"]
    folder.mkdir(parents=True, exist_ok=True)

    def one(name):
        item = tasks[name]
        key, source = answers(folder, name, item)
        data = dict(source=source)
        for k, cols in PLAN["panels"].items():
            rows = panel(item, cols)
            data[k] = {}
            for mode in ["hash", "stress"]:
                ids = groups(name, rows, mode == "stress")
                hits = [[0] * 3 for _ in range(max(ids) + 1)]
                for g, y, row in zip(ids, key, rows, strict=True):
                    for j, x in enumerate(row):
                        hits[g][j] += int(x == y)
                data[k][mode] = hits
        return name, data

    with ThreadPoolExecutor(max_workers=4) as pool:
        result = dict(pool.map(one, [k for k, d in tasks.items() if not d["missing"]]))
    print("Tasks", len(result), "rows", sum(tasks[k]["n"] for k in result))
    save("observed", dict(lock=LOCK, tasks=result), record)


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("folder", type=Path)
    ap.add_argument("--record", action="store_true")
    args = ap.parse_args()
    run(args.folder, args.record)
