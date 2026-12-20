"""Build or verify the standalone browser explorer from archived pair profiles."""

import argparse
import csv
import json
from pathlib import Path

HERE = Path(__file__).resolve().parent
TARGET = HERE.parents[1] / "docs/infomatrix/Explore.html"


def read(path):
    return csv.DictReader(path.read_text().splitlines())


def page():
    data = []
    for pair, profile, loss in zip(
        read(HERE.parent / "infomatrix_2027/pairs.csv"),
        read(HERE / "profiles.csv"),
        read(HERE / "thresholds.csv"),
        strict=True,
    ):
        record = [int(pair[c]) for c in ("column_A", "column_B", "shared_min", "shared_max")]
        for row in (profile, loss):
            if record[:2] != [int(row["column_A"]), int(row["column_B"])]:
                raise ValueError("Mismatch between pair tables")
        first = loss["first_loss"]
        record.append(1001 if first == "all_strict" else int(first))
        for field in ("lower_losses", "upper_gains"):
            record.append(list(map(int, profile[field].replace(":", " ").split())))
        data.append(json.dumps(record, separators=(",", ":")))
    template = (HERE / "explorer.template.html").read_text()
    return template.replace("/*PAIR_DATA*/", ",\n".join(data)).encode()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--write", action="store_true")
    if parser.parse_args().write:
        TARGET.write_bytes(page())
    elif TARGET.read_bytes() != page():
        raise SystemExit("Stale explorer. Run python benchmarks/pairing_stress/explorer.py --write")
    print("Verified standalone explorer against pair intervals, profiles and loss thresholds.")
