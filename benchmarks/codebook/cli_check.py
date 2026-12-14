"""Check the installed find/verify commands on two full-size natural pairs."""

import argparse
import json
import subprocess
import sys
from pathlib import Path
from tempfile import TemporaryDirectory

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
from compare import numeric
from sources import acquire, require


def audit(app, raw):
    acquire(raw)
    acquire(raw, "shape")
    for left, right, cells, shifted in [
        ("predictions.npy", "selector_predictions.npy", 5100000, 50000),
        ("picker_predictions.csv", "cifar5592_predictions.npy", 800000, 0),
    ]:
        with TemporaryDirectory() as tmp:
            proof = Path(tmp) / "proof.json"
            options = ["--proof", str(proof)]
            for name, option in ((left, "--left"), (right, "--right")):
                table = numeric(raw / name)
                dest = Path(tmp) / (name + ".csv")
                header = ",".join(f"{name}-{i}" for i in range(table.shape[1]))
                np.savetxt(dest, table, fmt="%d", delimiter=",", header=header, comments="")
                options.extend((option, str(dest)))
            found, checked = (
                json.loads(subprocess.check_output([app, command, *options]))
                for command in ("table-match", "table-verify")
            )
            require(found["status"] == "equivalent" and checked["status"] == "verified", "proof")
            require(found["moved_rows"] == found["moved_columns"] == 0, "order")
            for result in (found, checked):
                require(result["verified_cells"] == cells, "cells")
                require(result["recoded_cells"] == shifted, "shift")
                if shifted:
                    (change,) = result["recoded_columns"]
                    require(change["source_column"] == 58 and change["offset"] == 1, "offset")
            print(
                "VERIFIED",
                left,
                cells,
                shifted,
                found["forced_rows_lower"],
                found["forced_rows_upper"],
                flush=True,
            )
            data = json.loads(proof.read_bytes())
            data["rows"][0] = data["rows"][1]
            proof.write_text(json.dumps(data))
            proc = subprocess.run([app, "table-verify", *options], capture_output=True)
            require(proc.returncode == 2 and b"invalid permutation" in proc.stderr, "tamper")
            print("REJECTED duplicate row", left, flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--raw", type=Path, required=True)
    parser.add_argument("--app", type=Path, required=True)
    args = parser.parse_args()
    audit(args.app.resolve(), args.raw)
