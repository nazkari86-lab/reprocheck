"""Generate policies without any archived vote flags."""

import argparse
from hashlib import sha256
import json
from pathlib import Path
import sys

from reprocheck.one_error import plan_one
from reprocheck.public_review import encode, require

ROOT = Path(__file__).resolve().parent
PREV = ROOT.parent / "adaptive_review"
sys.path.insert(0, str(PREV))
from transfer import make  # noqa: E402


def data(file, name, pin=None):
    raw = (file / (name + ".json")).read_bytes()
    if pin:
        require(sha256(raw).hexdigest() == pin, name)
    return json.loads(raw)


def save(name, obj, record):
    path = ROOT / (name + ".json")
    raw = encode(obj)
    if record:
        with path.open("xb") as f:
            f.write(raw)
    require(raw == path.read_bytes(), name)
    print("MATCH", name, sha256(raw).hexdigest(), flush=True)


def build():
    pins = data(ROOT, "protocol")["pins"]
    src = ROOT.parent / "errata"
    panel = data(src, "panel", pins["panel"])
    prev = data(PREV, "plans", pins["plans"])
    plans = {}
    for name in ("primary", "history"):
        if name == "history":
            panel["edits"] = data(src, "controls")["latest"]["edits"]
        plan = plan_one(panel)
        old = prev[name]["50"]
        require(
            old["events"] == plan["events"]
            and plan["panel_sha256"] == old["panel_sha256"]
            and plan["plain"] == int(old["expected"]),
            "comparison",
        )
        plans[name] = plan
        print(
            name,
            plan["protected"],
            plan["selective"],
            plan["denominator"],
            "target",
            100 * plan["protected"] <= 95 * plan["selective"],
        )
    tables = data(PREV, "batches", pins["batches"])
    groups = {}
    for tag, blocks in tables.items():
        groups[tag] = [plan_one(make(codes)) for codes in blocks]
    return dict(panels=plans, groups=groups)


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--record", action="store_true")
    save("policies", build(), ap.parse_args().record)
