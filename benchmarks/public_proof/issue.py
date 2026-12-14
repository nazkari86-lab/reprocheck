"""Issuer only. Regenerate fresh authenticated public views from the pinned sources."""

import argparse
import json
import sys
from pathlib import Path
from tempfile import TemporaryDirectory

HERE = Path(__file__).resolve().parent
COST = HERE.parent / "certificate_cost"
sys.path[:0] = [str(HERE.parents[1] / "src"), str(COST)]
from reprocheck.public_review import publish  # noqa: E402
from sources import inputs  # noqa: E402


def issue(raw, out):
    panels, rules, _ = inputs(raw)
    out.mkdir(parents=True, exist_ok=False)
    for panel, scores in panels.items():
        ids = [f"q{i:05}" for i in range(len(scores))]
        table = "item_id," + ",".join(f"M{i:02}" for i in range(scores.shape[1])) + "\n"
        table += "".join(
            item + "," + ",".join(map(str, row)) + "\n"
            for item, row in zip(ids, scores.astype(int).tolist(), strict=True)
        )
        for name, flags in rules.items():
            key = panel + "-" + name
            case = out / key
            case.mkdir()
            csv = case / "scores.csv"
            csv.write_bytes(table.encode())
            witness = json.loads((COST / "results" / f"witness-{key}.json").read_bytes())
            policy = {
                "majority": "exclude when fewer than half the votes match",
                "agreement": "exclude when fewer than 80 percent of votes match",
            }[name]
            with TemporaryDirectory() as work:
                labels, hide = Path(work) / "flags.csv", Path(work) / "hide.txt"
                labels.write_text(
                    "item_id,exclude\n"
                    + "".join(
                        f"{item},{int(flag)}\n" for item, flag in zip(ids, flags, strict=True)
                    )
                )
                hide.write_text("".join(ids[i] + "\n" for i in witness["hidden"]))
                for mode in ("bundle", "greedy"):
                    receipt = publish(
                        csv, labels, 158, policy, case / mode, hide if mode == "bundle" else None
                    )
                    (case / (mode + ".sha256")).write_text(receipt["sha256"] + "\n")
                    print(key, mode, receipt["revealed"], receipt["sha256"], flush=True)


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--raw", type=Path, required=True)
    ap.add_argument("--out", type=Path, required=True)
    args = ap.parse_args()
    issue(args.raw, args.out)
