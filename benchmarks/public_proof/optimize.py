"""Optional untrusted price search. The integer verifier has no SciPy dependency."""

import argparse
import sys
from pathlib import Path

import numpy as np
from scipy.optimize import linprog
from scipy.sparse import csr_matrix, vstack

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[1] / "src"))
from reprocheck.public_review import PRICE, WEIGHTS, encode, load_public, require  # noqa: E402


def relaxation(view):
    n = len(view.panel.ids)

    def bits(mask):
        return np.unpackbits(
            np.frombuffer(mask.to_bytes((n + 7) // 8, "little"), dtype=np.uint8), bitorder="little"
        )[:n].astype(bool)

    # First n variables give the known outcome or keep for an unknown.
    # Additional variables represent exclusions for unknown items only.
    free = np.flatnonzero(~bits(view.kept | view.dropped))
    k = len(free)
    rows, rhs, keys = [], [], []
    for rank, side, demand in view.demands():
        keep, drop = bits(demand.keep), bits(demand.drop)
        known_drop = drop & bits(view.dropped)
        for c, d in WEIGHTS:
            cost = demand.cost(c, d)
            if not cost:
                continue
            rows.append(
                -np.r_[
                    c * keep.astype(np.int8) + d * known_drop.astype(np.int8),
                    d * drop[free].astype(np.int8),
                ]
            )
            rhs.append(-cost)
            keys.append((rank, side, c, d))
    both = csr_matrix(
        (np.ones(2 * k), (np.tile(np.arange(k), 2), np.r_[free, n + np.arange(k)])),
        shape=(k, n + k),
    )
    system = vstack(
        [csr_matrix(np.asarray(rows, dtype=np.int8).reshape((-1, n + k))), both], format="csr"
    )
    return system, np.r_[rhs, np.ones(k)], keys, free


def optimize(view):
    system, rhs, keys, free = relaxation(view)
    lp = linprog(np.ones(system.shape[1]), A_ub=system, b_ub=rhs, bounds=(0, 1), method="highs-ds")
    require(lp.success, lp.message)
    terms = []
    for key, marginal in zip(keys, lp.ineqlin.marginals[: len(keys)], strict=True):
        price = round(-float(marginal) * 10**7)
        if price > 0:
            terms.append([*key, price])
    view.bounds(terms)
    return terms, lp, free


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--scores", type=Path, required=True)
    ap.add_argument("--folder", type=Path, required=True)
    ap.add_argument("--sha256", required=True)
    ap.add_argument("--output", type=Path, required=True)
    args = ap.parse_args()
    public = load_public(args.scores, args.folder, args.sha256)
    terms, lp, _ = optimize(public)
    with args.output.open("xb") as f:
        f.write(encode({"schema": PRICE, "pin": args.sha256, "terms": terms}))
    print("LP", lp.fun, "integer bounds", public.bounds(terms), "revealed", public.size)
