"""Separate verification of sufficient masks and integer obstructions, no LP solver."""

import argparse
import json
import sys
from pathlib import Path

import numpy as np
from sources import ROOT, inputs, require

sys.path.insert(0, str(ROOT.parents[1] / "src"))
from reprocheck.review_minimum import wins  # noqa: E402


def read(name):
    return json.loads((ROOT / "results" / (name + ".json")).read_text())


def largest(n, ok):
    low, high = -1, n + 1
    while high - low > 1:
        at = (low + high) // 2
        if ok(at):
            low = at
        else:
            high = at
    return low


def verify(matrix, flags, key, terms, hidden):
    pairs = read(key)
    targets = []
    for r in pairs["ranked"][:158]:
        i, j = pairs["values"][r][:2]
        a = matrix[:, i] & ~matrix[:, j]
        b = matrix[:, j] & ~matrix[:, i]
        x, y = int(a[~flags].sum()), int(b[~flags].sum())
        target = wins(x, y) or wins(y, x)
        require(target == bool(pairs["values"][r][7]), "full outcome")
        # Recalculate bounds from scratch for each of the 158 targets.
        ka, kb = int(a[~flags & ~hidden].sum()), int(b[~flags & ~hidden].sum())
        ma, mb = int(a[~flags | hidden].sum()), int(b[~flags | hidden].sum())
        if target:
            require(wins(ka, mb) or wins(kb, ma), "can lose rejection")
        else:
            require(not wins(ma, kb) and not wins(mb, ka), "can gain rejection")
        targets.append((a, b, x, y, target))
    # Branch on all discordant rows of the selected orientation that can
    # deteriorate its conclusion. Compute directly from the raw scores.
    branch_sets = []
    for a, b, x, y, target in targets:
        for left, right, p, q in ((a, b, x, y), (b, a, y, x)):
            if target and not wins(p, q):
                continue
            branch_sets.append(
                (left & (~flags if target else flags)) | (right & (flags if target else ~flags))
            )
    require(len(terms) == (2 if key == "5592-agreement" else 1), "branch coverage")
    scale = 1000000
    numerators = []
    for branch, scheme in enumerate(terms):
        charge = [0] * len(flags)
        total = 0
        for rank, direction, c, d, weight in scheme:
            require(all(type(n) is int and n >= 0 for n in (weight, c, d)), "bad charge")
            if rank == -1:
                require(len(terms) == 2, "unexpected split")
                sign = 1 if branch == 0 else -1
                total += weight * (14 if branch == 0 else -15)
                for r in np.flatnonzero(branch_sets[112]):
                    charge[r] += weight * sign
                continue
            require(0 <= rank < 158 and direction in (0, 1), "unselected constraint")
            a, b, x, y, target = targets[rank]
            if direction:
                a, b, x, y = b, a, y, x
            if target:
                require(wins(x, y), "wrong orientation")
                first, second = a & ~flags, b & flags
                # Enumerate the dropped losses, binary search the hidden wins.
                cap = max(
                    c * u + d * v
                    for v in range(int(second.sum()) + 1)
                    if (u := largest(x, lambda t: wins(x - t, y + v))) >= 0
                )
            else:
                first, second = a & flags, b & ~flags
                # Enumerate excluded wins first, reversing the LP generator's search.
                cap = max(
                    c * u + d * v
                    for u in range(int(first.sum()) + 1)
                    if (v := largest(y, lambda t: not wins(x + u, y - t))) >= 0
                )
            for r in np.flatnonzero(first):
                charge[r] += weight * c
            for r in np.flatnonzero(second):
                charge[r] += weight * d
            total += weight * cap
        total += sum(max(0, scale - paid) for paid in charge)
        numerators.append(total)
    require(max(numerators) // scale == int(hidden.sum()), "lower and upper bounds differ")
    return numerators


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--raw", type=Path, required=True)
    panels, rules, _ = inputs(parser.parse_args().raw)
    for key, claims in read("exact").items():
        panel, rule = key.split("-")
        hidden = np.zeros(10000, dtype=bool)
        hidden[read("witness-" + key)["hidden"]] = True
        result = verify(panels[panel], rules[rule], key, read("terms")[key], hidden)
        require(result == claims["dual_numerators"], "bound metadata")
        require(
            int(hidden.sum()) == claims["hidden"] == 10000 - claims["minimum"], "published size"
        )
        print("EXACT", key, claims["minimum"], result, flush=True)
