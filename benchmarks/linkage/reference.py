"""Full square SciPy assignments. Each outcome is recomputed from the original files."""

import numpy as np
from scipy.optimize import linear_sum_assignment
from panels import PAIRS, options, panels, save


def square(pred, labels):
    totals = np.zeros((len(PAIRS), 2), dtype=np.int64)
    for k in range(1000):
        s = slice(k * 50, k * 50 + 50)
        scores = np.ascontiguousarray(labels[s][:, pred[s].T].transpose(1, 2, 0), dtype=np.float64)
        for idx, (a, b) in enumerate(PAIRS):
            cost = scores[a] - scores[b]
            for side in (0, 1):
                u, v = linear_sum_assignment(cost, maximize=bool(side))
                totals[idx, side] += int(cost[u, v].sum())
        if (k + 1) % 100 == 0:
            print("Original-class blocks", k + 1, flush=True)
    return totals.tolist()


if __name__ == "__main__":
    parser = options()
    parser.add_argument("--create", action="store_true")
    args = parser.parse_args()
    x, labels, hashes = panels(args)
    bounds = square(x, labels)
    save("endpoints", {"sha256": hashes, "pairs": PAIRS, "bounds": bounds}, args.create)
