"""Re-use the locked TabRepo catalog and range reader. Fetch no keys."""

import argparse
from concurrent.futures import ThreadPoolExecutor
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parent
PREV = ROOT.parent / "private_coin"
sys.path.insert(0, str(PREV))

from predictions import TASKS, catalog, encode, need, read_task, sha  # noqa: E402

PLAN = json.loads((ROOT / "protocol.json").read_bytes())
PAIRS = PLAN["pairs"]


def freeze(name, data, record):
    file = ROOT / (name + ".json")
    raw = encode(data)
    if record:
        with file.open("xb") as out:
            out.write(raw)
    need(file.read_bytes() == raw, name + " drift")
    print("MATCH", name, sha(raw))


def views(folder, name, fetch=False):
    return {
        pair: read_task(folder, name, fetch, PLAN["fold"], models, 2 * j)
        for j, (pair, models) in enumerate(PAIRS.items())
    }


def acquire(folder, record):
    for name, token in PLAN["previous"].items():
        need(sha((PREV / (name + ".json")).read_bytes()) == token, name + " selection")
    folder.mkdir(exist_ok=True, parents=True)
    catalog(folder)

    def one(name):
        return name, {k: v[0] for k, v in views(folder, name, True).items()}

    with ThreadPoolExecutor(max_workers=4) as pool:
        table = dict(pool.map(one, sorted(TASKS)))
    for pair in PAIRS:
        unavailable = [name for name, v in table.items() if "missing" in v[pair]]
        print(pair, len(table) - len(unavailable), "missing", unavailable)
        need(len(table) - len(unavailable) >= 35, "coverage too low")
    freeze("inputs", table, record)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("folder", type=Path)
    parser.add_argument("--record", action="store_true")
    args = parser.parse_args()
    acquire(args.folder, args.record)
