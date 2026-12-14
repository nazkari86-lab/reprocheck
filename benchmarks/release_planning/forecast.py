"""Blind to the actual orders: generate the full channel and all candidate policies."""

import argparse
from hashlib import sha256
import json
from pathlib import Path

from reprocheck.public_review import encode, require
from reprocheck.release_planner import Channel, build_channel, report

HERE = Path(__file__).resolve().parent
PLAN = json.loads((HERE / "protocol.json").read_bytes())


def tables():
    raw = (HERE / "tables.json").read_bytes()
    require(sha256(raw).hexdigest() == PLAN["tables_sha256"], "public table drift")
    return json.loads(raw)


def serialize(c: Channel) -> bytes:
    return encode(
        dict(
            models=c.models,
            states=c.states,
            layout=c.layout,
            tables={
                name: [[a, b, vec] for (a, b), vec in sorted(out.items())]
                for name, out in c.tables.items()
            },
        )
    )


def restore(folder: Path, name: str, record: dict) -> Channel:
    raw = (folder / (name + ".channel")).read_bytes()
    require(sha256(raw).hexdigest() == record["channel_sha256"], "public forecast changed")
    obj = json.loads(raw)
    obj["tables"] = {
        prior: {(tuple(a), tuple(b)): mass for a, b, mass in rows}
        for prior, rows in obj["tables"].items()
    }
    c = Channel(**obj)
    require(report(c) == record["forecast"], "planning policy changed")
    return c


def run(folder: Path):
    folder.mkdir(exist_ok=True, parents=True)
    data = {}
    for name, table in tables().items():
        c = build_channel(table)
        encoded = serialize(c)
        (folder / (name + ".channel")).write_bytes(encoded)
        x = report(c)
        print(
            name,
            x["states"],
            x["recommended"],
            x["expected_only"],
            x["options"][-1]["outcomes"],
            flush=True,
        )
        data[name] = {"channel_sha256": sha256(encoded).hexdigest(), "forecast": x}
    return data


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("folder", type=Path)
    ap.add_argument("--create", action="store_true")
    args = ap.parse_args()
    out = run(args.folder)
    raw = (json.dumps(out, sort_keys=True, indent=2) + "\n").encode()
    path = HERE / "predictions.json"
    if args.create:
        with path.open("xb") as f:
            f.write(raw)
    require(raw == path.read_bytes(), "ex ante results drift")
    print("MATCH", sha256(raw).hexdigest())
