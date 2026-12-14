"""Compare checked public results with the previous full-label study and greedy baseline."""

import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from check import HERE, check
from reprocheck.public_review import encode, load_public, require


def study(issued, candidates):
    older = HERE.parent / "certificate_cost/results"
    exact = json.loads((older / "exact.json").read_bytes())
    report = {}
    for key, reference in sorted(exact.items(), reverse=True):
        case = issued / key
        scores = case / "scores.csv"
        pin = (case / "bundle.sha256").read_text().strip()
        view, row = check(scores, case / "bundle", pin, candidates / (key + ".json"))
        # Do not let any of the following information into the public bound.
        greedy = load_public(scores, case / "greedy", (case / "greedy.sha256").read_text().strip())
        require(
            view.policy == greedy.policy
            and view.signs == greedy.signs
            and not (view.kept & greedy.dropped or view.dropped & greedy.kept),
            "greedy inconsistency",
        )
        prior = json.loads((older / (key + ".json")).read_bytes())
        ranked = [prior["values"][i] for i in prior["ranked"][:158]]
        require(
            [tuple(r[:2]) for r in ranked] == view.panel.pairs
            and [r[7] for r in ranked] == list(map(bool, view.signs)),
            "prior ranking or decisions",
        )
        require(view.size == reference["minimum"] <= greedy.size, "prior minimum mismatch")
        report[key] = {**row, "greedy": greedy.size, "full_minimum": reference["minimum"]}
        print(
            key,
            "greedy",
            greedy.size,
            "full",
            view.size,
            "public",
            row["lower"],
            "to",
            row["alternative"],
            "gap",
            row["gap"],
            "unresolved",
            row["unresolved"],
            flush=True,
        )
    return encode(report)


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--issued", type=Path, required=True)
    ap.add_argument("--candidates", type=Path, default=HERE / "results")
    ap.add_argument("--save", type=Path)
    args = ap.parse_args()
    blob = study(args.issued, args.candidates)
    if args.save:
        with args.save.open("xb") as f:
            f.write(blob)
    else:
        require(blob == (HERE / "results/summary.json").read_bytes(), "result changed")
        print("MATCH public proof results")
