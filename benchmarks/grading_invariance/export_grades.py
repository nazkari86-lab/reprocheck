"""Export just the numerical grading fields of the CC BY 4.0 discovery cohort."""

import argparse
import csv
from pathlib import Path

import pyarrow.parquet as pq
from acquire import ROOT, sha
import json


def export(raw, output):
    source = raw / "discovery.parquet"
    if sha(source) != json.loads((ROOT / "files.lock.json").read_text())["discovery"]:
        raise ValueError("Unexpected discovery file")
    names = ["item_id", "model_id", "cleaned_response", "label", "score"]
    rows = pq.read_table(source, columns=names).to_pylist()
    with output.open("x", encoding="utf-8", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=names, lineterminator="\n")
        writer.writeheader()
        for row in sorted(rows, key=lambda r: (r["item_id"], r["model_id"])):
            if row["score"] not in (0, 1) or any(
                str(v).startswith(("=", "+", "-", "@")) for v in row.values()
            ):
                raise ValueError("Unexpected data in frozen cohort")
            row["score"] = int(row["score"])
            writer.writerow(row)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--raw", type=Path, required=True)
    parser.add_argument("--csv", type=Path, required=True)
    args = parser.parse_args()
    export(args.raw, args.csv)
