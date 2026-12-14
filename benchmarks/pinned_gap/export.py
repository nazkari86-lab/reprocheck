"""Make one browser packet only after verifying the three exact public inputs."""

import argparse
import json
from pathlib import Path
from tempfile import TemporaryDirectory

from roster import need, verify_packet


def read(path):
    with path.open("rb") as handle:
        b = handle.read(512001)
    need(len(b) <= 512000, "oversize")
    return b.decode("utf-8")


def export(binary, panel, anchor, pin, report, destination):
    entry = [read(panel), read(anchor), pin, read(report)]
    with TemporaryDirectory() as temp:
        result = verify_packet(binary, Path(temp), entry)
    with destination.open("x", encoding="utf-8") as out:
        json.dump(entry, out, ensure_ascii=True, separators=(",", ":"))
    print("PASS", result["slot"], "certified" if result["certified"] else "abstained")


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    for field in ["binary", "panel", "anchor", "pin", "report", "destination"]:
        ap.add_argument(field, type=str if field == "pin" else Path)
    args = ap.parse_args()
    export(args.binary.resolve(), args.panel, args.anchor, args.pin, args.report, args.destination)
