"""Split registered rows by position. Forecast inputs use only column two."""

from hashlib import sha256
from pathlib import Path
import argparse
import csv
import json

HERE = Path(__file__).resolve().parent
PLAN = json.loads((HERE / "protocol.json").read_bytes())
PINS = json.loads((HERE / "inputs.json").read_bytes())


def check(ok, msg):
    if not ok:
        raise ValueError(msg)


def token(value):
    x = float(value)
    check(x in (0, 1), "nonbinary input")
    return str(int(x))


def load_rows(folder, name, model):
    key = f"{model}.{name}.csv"
    data = (folder / key).read_bytes()
    check(sha256(data).hexdigest() == PINS[key], "source changed")
    rows = list(csv.reader(data.decode("utf-8-sig").splitlines()))
    body = [r for r in rows[3:] if r]
    check(len(body) == PLAN["tasks"][name] and all(len(r) >= 2 for r in body), key + " row count")
    return rows[:3], body


def blocks(name):
    n = PLAN["tasks"][name]
    size = (n + 31) // 32
    order = sorted(range(n), key=lambda i: sha256(f"rc47/{name}/{i}".encode()).digest())
    for j in range(size):
        yield f"{name}/{j}", order[j::size]


def public(folder):
    panels = {}
    for name in PLAN["tasks"]:
        predictions = []
        for m in PLAN["models"]:
            _, body = load_rows(folder, name, m)
            predictions.append([token(row[1]) for row in body])
        for panel, ids in blocks(name):
            panels[panel] = ["".join(column[i] for column in predictions) for i in ids]
    check(len(panels) == 883 and sum(map(len, panels.values())) == 27708, "size drift")
    return panels


def canonical(data):
    return (json.dumps(data, sort_keys=True, separators=(",", ":")) + "\n").encode()


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("raw", type=Path)
    ap.add_argument("dest", type=Path)
    args = ap.parse_args()
    output = canonical(public(args.raw))
    args.dest.write_bytes(output)
    print("PUBLIC", sha256(output).hexdigest())
