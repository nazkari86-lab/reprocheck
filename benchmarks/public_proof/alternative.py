"""Search for a shorter hypothetical proof consistent with the disclosed flags."""

import argparse
from pathlib import Path

import numpy as np
from optimize import optimize
from reprocheck.public_review import Public, _greedy, encode, indices, load_public, require


def candidate(view):
    terms, lp, free = optimize(view)
    n = len(view.panel.ids)
    retention, exclusion = lp.x[:n], lp.x[n:]
    priority = retention.copy()
    priority[free] += exclusion
    best = view
    # Two opposite completions for rows with no LP preference.
    for choose_drop in (exclusion > retention[free], exclusion >= retention[free]):
        dropped = view.dropped | sum(1 << int(i) for i in free[choose_drop])
        offered = _greedy(view.panel, dropped, np.round(priority, 7).tolist())
        other = Public.check(view.panel, offered & ~dropped, offered & dropped, view.policy)
        require(other.signs == view.signs, "incompatible alternative")
        if other.size < best.size:
            best = other
    return {
        "remove": list(indices((view.dropped | view.kept) & ~(best.dropped | best.kept))),
        "extra_keep": list(indices(best.kept & ~view.kept)),
        "extra_drop": list(indices(best.dropped & ~view.dropped)),
        "terms": terms,
    }


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--issued", type=Path, required=True)
    ap.add_argument("--out", type=Path, required=True)
    args = ap.parse_args()
    args.out.mkdir(parents=True, exist_ok=False)
    for case in sorted(args.issued.iterdir(), reverse=True):
        if not case.is_dir():
            continue
        pin = (case / "bundle.sha256").read_text().strip()
        view = load_public(case / "scores.csv", case / "bundle", pin)
        result = candidate(view)
        (args.out / (case.name + ".json")).write_bytes(encode(result))
        print(
            case.name,
            view.size,
            view.bounds(result["terms"]),
            {k: len(v) for k, v in result.items()},
            flush=True,
        )
