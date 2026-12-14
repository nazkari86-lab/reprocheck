"""Public-only production of whole-fold hash commitments and policy assignments."""

from fractions import Fraction as F
import argparse
import json
from pathlib import Path

from inputs import PAIRS, PLAN, ROOT, TASKS, encode, freeze, need, sha, views

DEST = ROOT / "locked_profiles.json"

PINS = {
    "protocol": "b95e45335601b14cdfe015c24f928ee4147085206e468542faf0a35920dbf235",
    "inputs": "7305e27149ca83228755301bf0bd1ac11871a34d61226534f9d050455ed08a41",
    "profiles": "c92f591a8b030fc470fe01f06f76322e8ee47285408d2cc5637c73621c9f72f5",
}


def pinned():
    for name, token in PINS.items():
        path = DEST if name == "profiles" else ROOT / (name + ".json")
        need(sha(path.read_bytes()) == token, "changed " + name)
    return json.loads(DEST.read_bytes()), json.loads((ROOT / "inputs.json").read_bytes())


def build(folder, record):
    rows, meta = pinned()
    tasks = {k: {} for k in PAIRS}
    for name in sorted(TASKS):
        for key, (info, vec) in views(folder, name).items():
            need(info == meta[name][key], "changed forecasts")
            if not vec:
                continue
            first, second = vec
            panel = dict(
                models=PAIRS[key], rows=[a + b for a, b in zip(first, second, strict=True)]
            )
            d = sum(a != b for a, b in zip(first, second, strict=True))
            selected = {
                n: (n + "/" + str(d % 2) if d >= m + 2 else None)
                for n, (m, _) in PLAN["settings"].items()
            }
            tasks[key][name] = dict(
                first=first, second=second, d=d, panel=sha(encode(panel)), selected=selected
            )
    for key, data in tasks.items():
        print(
            key,
            len(data),
            "tasks",
            sum(len(x["first"]) for x in data.values()),
            "rows",
            sum(x["d"] > 32 for x in data.values()),
            "beyond 32",
        )
        for setting in PLAN["settings"]:
            keys = [x["selected"][setting] for x in data.values() if x["selected"][setting]]
            floor = sum(F(rows[n]["protected"]["lower"]) for n in keys) / len(data)
            print(setting, len(keys), "above guard, conditional floor over tasks", float(floor))
    freeze("forecast", dict(pins=PINS, tasks=tasks), record)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("folder", type=Path)
    parser.add_argument("--record", action="store_true")
    args = parser.parse_args()
    build(args.folder, args.record)
