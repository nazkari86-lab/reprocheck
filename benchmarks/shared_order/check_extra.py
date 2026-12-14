"""Short lower certificate for the price of auditing one fixed disclosure.

All inputs needed here are public. Run check_public.py first to verify
the original order and later with the supplement to prove sufficiency.
The three choices of batches were found post hoc on the research panel.
No hypothetical alternative is claimed to open a real commitment.
"""

import argparse
import csv
import hashlib
import io
import json
from collections import defaultdict
from itertools import product
from pathlib import Path

ANCHOR = "a350ee0d467d1843e4c3d7dac026e126cc05da81ef26c00d5447d425701371ce"
PROOF = "cc979cfc01bc9b8735ce092225a1b3350ded403a283379b1f8149676e7c9c2a2"
# Batches removed from the 836-row witness and newly opened batches.
SWAPS = (
    ((116, 192), (73,)),
    ((116, 192, 222), (119,)),
    ((137, 192, 222), (58, 205)),
)


def require(ok, reason):
    if not ok:
        raise ValueError(reason)


def pinned(path, digest):
    data = path.read_bytes()
    require(hashlib.sha256(data).hexdigest() == digest, "different release: " + path.name)
    return data


def check(folder):
    a = json.loads(pinned(folder / "order/anchor.json", ANCHOR))
    proof = json.loads(pinned(folder / "order/proof.json", PROOF))
    buf = pinned(folder / "scores.csv", a["scores_sha256"])
    by_name = defaultdict(list)
    scores = []
    rows = csv.reader(io.StringIO(buf.decode()))
    next(rows)
    for i, row in enumerate(rows):
        require(int(row[0]) == i, "nonconsecutive rows")
        by_name[row[1]].append(i)
        scores.append(tuple(map(int, row[2:])))
    names = sorted(by_name)
    batches = [by_name[name] for name in names]
    counts = a["counts"]
    actual = {i for i, excluded, _ in proof["rows"] if excluded}
    original = set(proof["open"])
    leaders = [i for (i,) in a["ranking"]]
    claims = list(zip(leaders, leaders[1:])) + [
        (leaders[-1], i) for i in range(42) if i not in leaders
    ]
    require(len(claims) == 41, "expected five singletons")

    def cost(selection):
        return sum(len(batches[b]) for b in selection)

    def witness(keep, add):
        # In the hypothetical disclosure the remaining batches range over
        # all allowed exclusions. Every added batch has exactly one flag.
        # Search its location from the score matrix, without any label file.
        unknown = set(range(len(batches))) - keep - set(add)
        known_removed = {i for b in keep for i in batches[b] if i in actual}
        tests = []
        for x, y in claims:
            delta = [r[x] - r[y] for r in scores]
            adversarial = sum(
                sum(sorted((delta[i] for i in batches[b]), reverse=True)[: counts[b]])
                for b in unknown
                if counts[b]
            )
            margin = sum(delta) - adversarial - sum(delta[i] for i in known_removed)
            tests.append((margin, delta))
        for proposed in product(*(batches[b] for b in add)):
            if all(m - sum(d[i] for i in proposed) >= 1 for m, d in tests):
                return list(proposed)
        raise ValueError("no cheaper compatible alternative")

    require(cost(original) == 836, "different proof")
    touched, cuts = set(), []
    for drop, add in SWAPS:
        require(set(drop) <= original and original.isdisjoint(add), "invalid substitution")
        require(touched.isdisjoint(add) and all(counts[b] == 1 for b in add), "invalid support")
        keep = original - set(drop)
        cheaper = cost(keep | set(add))
        require(cheaper < cost(original), "not cheaper")
        flags = witness(keep, add)
        cuts.append(
            {
                "must_touch": list(add),
                "prices": [len(batches[b]) for b in add],
                "counterfactual_cost": cheaper,
                "possible_exclusions": flags,
            }
        )
        touched.update(add)
    # Missing any one support leaves a cheaper possible proof. Its new flags
    # can coexist with *any* evidence outside the support, including evidence
    # in dropped original batches. Disjointness permits summing the minima.
    bound = sum(min(c["prices"]) for c in cuts)
    require(bound == 107, "wrong bound")
    return {"original": cost(original), "cuts": cuts, "necessary_extra": bound}


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--folder", type=Path, required=True)
    args = parser.parse_args()
    print(json.dumps(check(args.folder), indent=2))
