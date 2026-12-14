"""Generate public primary and optional cost-audit files. Keep all true flags separate."""

import argparse
import csv
import json
from pathlib import Path

from inputs import FIX, HERE, LOCK, load, require
from reprocheck.order_proof import publish_order, verify_order
from reprocheck.public_review import encode, indices


def issue(dest, private):
    dest.mkdir(parents=True, exist_ok=False)
    private.mkdir(parents=True, exist_ok=False)
    p, e, keys = load("primary")
    membership = {i: name for name, bits in zip(keys, p.batches) for i in indices(bits)}
    with (dest / "scores.csv").open("x", newline="") as stream:
        writer = csv.writer(stream, lineterminator="\n")
        writer.writerow(["item_id", "batch", *LOCK["targets"]])
        for i in range(FIX["size"]):
            writer.writerow([i, membership[i], *((c >> i) & 1 for c in p.columns)])
    with (private / "flags.csv").open("x", newline="") as stream:
        writer = csv.writer(stream, lineterminator="\n")
        writer.writerow(["item_id", "exclude"])
        for i in range(FIX["size"]):
            writer.writerow([i, (e >> i) & 1])
    candidate = json.loads((HERE / "candidates.json").read_bytes())["primary-5"]
    weights = json.loads((HERE / "multipliers.json").read_bytes())["primary-5"]
    meta = json.loads((HERE / "minimality.json").read_bytes())
    (private / "proposal.json").write_bytes(
        encode({"open": candidate["opened"], "weights": weights})
    )
    (private / "extra.json").write_bytes(
        encode({"extra": meta["extra"], "weights": [meta["prices"]]})
    )
    folder = dest / "order"
    result = publish_order(
        dest / "scores.csv",
        private / "flags.csv",
        5,
        "wrong_groundtruth",
        folder,
        private / "proposal.json",
        private / "extra.json",
    )
    pin = result["anchor_sha256"]
    primary = verify_order(dest / "scores.csv", folder, pin)
    require(primary["cost"] == 836 and primary["shared_lower"] == 816, "primary proof")
    require(result["total_rows"] == 943 and result["minimum_certified"], "minimality supplement")
    (dest / "anchor.sha256").write_text(pin + "\n")
    print("ISSUED", pin)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--public", type=Path, required=True)
    parser.add_argument("--private", type=Path, required=True)
    args = parser.parse_args()
    issue(args.public, args.private)
