"""Verify public evidence and a hypothetical shorter proof. No data fetch or solver."""

import argparse
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[1] / "src"))
from reprocheck.public_review import Public, encode, load_public, read_object, require  # noqa: E402
from reprocheck.review_risk import mask  # noqa: E402


def check(scores, folder, pin, candidate):
    view = load_public(scores, folder, pin)
    plan = read_object(candidate.read_bytes(), {"terms", "remove", "extra_keep", "extra_drop"})
    single, lower = view.bounds(plan["terms"])

    def bits(key):
        ids = plan[key]
        require(
            isinstance(ids, list)
            and all(type(i) is int and 0 <= i < len(view.panel.ids) for i in ids)
            and ids == sorted(set(ids)),
            "invalid alternative indices",
        )
        return mask(ids)

    remove, keep, drop = map(bits, ("remove", "extra_keep", "extra_drop"))
    visible = view.kept | view.dropped
    require(
        remove & ~visible == 0 and (keep | drop) & visible == 0, "alternative changed known flags"
    )
    # An alternative is a different possible world with the same public flags.
    # The Merkle root for that different world would be different.
    other = Public.check(
        view.panel, (view.kept & ~remove) | keep, (view.dropped & ~remove) | drop, view.policy
    )
    require(
        other.signs == view.signs and lower <= other.size <= view.size,
        "incompatible or weaker proof",
    )
    return view, {
        "scores_sha256": view.panel.digest,
        "pairs": len(view.signs),
        "rejections": sum(map(bool, view.signs)),
        "revealed": view.size,
        "single": single,
        "lower": lower,
        "gap": view.size - lower,
        "alternative": other.size,
        "unresolved": other.size - lower,
        "removed": remove.bit_count(),
        "hypothetical_kept": keep.bit_count(),
        "hypothetical_excluded": drop.bit_count(),
        "price_terms": len(plan["terms"]),
    }


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--scores", type=Path, required=True)
    ap.add_argument("--folder", type=Path, required=True)
    ap.add_argument("--sha256", required=True)
    ap.add_argument("--candidate", type=Path, required=True)
    args = ap.parse_args()
    print(encode(check(args.scores, args.folder, args.sha256, args.candidate)[1]).decode(), end="")
