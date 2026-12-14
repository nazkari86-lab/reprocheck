"""Exercise the installed application with all 50,000 rows and adversarial proofs."""

import csv
import json
import subprocess
import tempfile
from pathlib import Path

import numpy as np
from panels import HERE, options, panels, require
from plan_links import plan


def run(args):
    x, y, _ = panels(args)
    report = json.loads((HERE / "results/summary.json").read_bytes())
    records = {**report["examples"], "named": report["named"][0]}
    app = args.app.resolve()
    with tempfile.TemporaryDirectory() as tmp:
        for key, row in records.items():
            if row is None:
                continue
            a, b, nominal, lo, hi, *_ = row
            proof = Path(tmp) / (key + ".json")
            src = Path(tmp) / (key + ".csv")
            with src.open("w", newline="") as f:
                output = csv.writer(f)
                output.writerow(["block", "a", "b", "accepted"])
                for i, (u, v) in enumerate(x[:, [a, b]]):
                    accepted = "|".join(map(str, np.flatnonzero(y[i]) + 1)) or "-"
                    output.writerow([i // 50, int(u) + 1, int(v) + 1, accepted])
            opts = ["--rows", str(src), "--proof", str(proof)]
            for action in ("link-bounds", "link-verify"):
                data = json.loads(subprocess.check_output([app, action, *opts]))
                require(data["retained"] == 46837 and data["blocks"] == 1000, "denominators")
                require(
                    [data[k] for k in ("nominal_gap", "min_gap", "max_gap")] == [nominal, lo, hi],
                    "endpoint mismatch",
                )
            print("VERIFIED", key, nominal, lo, hi, flush=True)
            if key == "named":
                count = plan(src, proof, 468)["minimum_blocks"]
                cost = json.loads((HERE / "results/recovery.json").read_bytes())["pairs"][0][
                    "width_first"
                ][0]
                require(count == cost, "query cost mismatch")
                print("PLAN", key, count, flush=True)
            witness = json.loads(proof.read_bytes())
            for kind in ["map", "row"]:
                corrupt = witness["bounds"][0][0][kind]
                old = corrupt[0]
                corrupt[0] = corrupt[1] if kind == "map" else old + 10
                proof.write_text(json.dumps(witness))
                p = subprocess.run([app, "link-verify", *opts], capture_output=True)
                reason = b"not a permutation" if kind == "map" else b"infeasible dual"
                require(p.returncode == 2 and reason in p.stderr, "did not detect tamper")
                print("REJECTED", key, kind, flush=True)
                corrupt[0] = old


if __name__ == "__main__":
    parser = options()
    parser.add_argument("--app", type=Path, required=True)
    run(parser.parse_args())
