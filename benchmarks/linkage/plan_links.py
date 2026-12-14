"""Smallest set of whole blocks to resolve for a guaranteed width in hit counts."""

import argparse
import csv
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "src"))
from reprocheck.link_bounds import _read, check, link_csv


def select(widths, target):
    if target < 0:
        raise ValueError("target width must be nonnegative")
    order = sorted(range(len(widths)), key=lambda i: -widths[i])
    residual = sum(widths)
    for k, i in enumerate(order):
        if residual <= target:
            return order[:k], residual
        residual -= widths[i]
    return order, residual


def plan(rows, proof, target):
    verified = link_csv(rows, proof, checking=True)
    blocks, digest = _read(rows)
    with rows.open(encoding="utf-8-sig", newline="") as stream:
        names = list(dict.fromkeys(r["block"] for r in csv.DictReader(stream)))
    data = json.loads(proof.read_bytes())
    if digest != verified["sha256"] or digest != data["sha256"] or len(names) != len(blocks):
        raise ValueError("inconsistent inputs")
    widths = [
        check(block, hi, -1) - check(block, lo, 1)
        for block, (lo, hi) in zip(blocks, data["bounds"], strict=True)
    ]
    choice, residual = select(widths, target)
    return {
        "sha256": digest,
        "initial_width": sum(widths),
        "requested_width": target,
        "minimum_blocks": len(choice),
        "residual_width": residual,
        "resolve": [names[i] for i in choice],
        "scope": "Equal cost per completely resolved block. Does not guarantee a strict leader.",
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--rows", type=Path, required=True)
    parser.add_argument("--proof", type=Path, required=True)
    parser.add_argument("--width", type=int, required=True)
    args = parser.parse_args()
    print(json.dumps(plan(args.rows, args.proof, args.width), indent=2))
