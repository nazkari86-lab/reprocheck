"""Repeat the registered scenarios using only Python and the compact fixture."""

import hashlib
import json
import random
import sys
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT.parents[1] / "src"))
from reprocheck.review_risk import MODES, Evidence, certify, mask  # noqa: E402


def trial(table, frame, prefix, draw, flags, truth, joint):
    observed = (draw | prefix) & flags
    bound = certify(table, frame, prefix, draw, observed, joint=joint)
    remaining = flags & frame & ~draw
    row = {
        "sample_hits": (draw & flags).bit_count(),
        "prefix_hits": (prefix & flags).bit_count(),
        "remaining": remaining.bit_count(),
        "cap": bound.residual,
        "cap_miss": int(remaining.bit_count() > bound.residual),
        "side_miss": int(
            any(
                (side & remaining).bit_count() > limit
                for sides, limits in zip(table.sides, bound.caps, strict=True)
                for side, limit in zip(sides, limits, strict=True)
            )
        ),
    }
    for mode in MODES:
        outcomes = bound.outcomes[mode]
        row[mode] = len(outcomes) - outcomes.count(None)
        row[mode + "_errors"] = sum(
            x is not None and x != y for x, y in zip(outcomes, truth[mode], strict=True)
        )
        row[mode + "_miss"] = int(row[mode + "_errors"] > 0)
    return row


def run():
    protocol = json.loads((ROOT / "protocol.json").read_text())
    data = json.loads((ROOT / "fixture.json").read_text())
    size = data["size"]
    table = Evidence.from_columns([int(v, 16) for v in data["columns"]])
    full = (1 << size) - 1
    if size != 5653 or len(table.pairs) != 861 or table.eligible & ~full:
        raise ValueError("unexpected panel")
    consensus = [i for i in data["consensus"] if (1 << i) & table.eligible]
    if sorted(data["consensus"]) != list(range(size)):
        raise ValueError("invalid ranking")
    summary = {"eligible": len(consensus), "pairs": len(table.pairs), "series": []}
    trials = []
    for policy, labels in data["policies"].items():
        flags = mask(labels)
        truth = certify(table, full, 0, full, flags).outcomes
        for pct in protocol["percent"]:
            budget = (size * pct + 99) // 100
            for design in ("all", "uniform", "hybrid", "invalid"):
                prefix = mask(consensus[: budget // 4]) if design == "hybrid" else 0
                frame = (full if design == "all" else table.eligible) & ~prefix
                pool = [i for i in range(size) if (1 << i) & frame]
                repeats = 1 if design == "invalid" else protocol["trials"]
                draws = (
                    [mask(consensus[-budget:])]
                    if design == "invalid"
                    else [
                        mask(
                            random.Random(protocol["seed_start"] + j).sample(
                                pool, budget - prefix.bit_count()
                            )
                        )
                        for j in range(repeats)
                    ]
                )
                for method in ("global", "joint"):
                    rows = [
                        trial(table, frame, prefix, draw, flags, truth, method == "joint")
                        for draw in draws
                    ]
                    totals = Counter()
                    for row in rows:
                        totals.update(row)
                    summary["series"].append(
                        {
                            "policy": policy,
                            "budget": budget,
                            "percent": pct,
                            "design": design,
                            "method": method,
                            "population": len(pool),
                            "prefix": prefix.bit_count(),
                            "trials": repeats,
                            "first": rows[0],
                            "sum": dict(totals),
                            "holm_range": [
                                min(r["holm"] for r in rows),
                                max(r["holm"] for r in rows),
                            ],
                        }
                    )
                    trials.append([[row[k] for k in sorted(row)] for row in rows])
    return {"summary": summary, "trials": {"fields": sorted(rows[0]), "series": trials}}


if __name__ == "__main__":
    for name, data in run().items():
        content = (json.dumps(data, sort_keys=True, separators=(",", ":")) + "\n").encode()
        path = ROOT / (name + ".json")
        if not path.exists():
            with path.open("xb") as handle:
                handle.write(content)
        if path.read_bytes() != content:
            raise ValueError("result mismatch in " + name)
        print("MATCH", path.name, hashlib.sha256(content).hexdigest())
