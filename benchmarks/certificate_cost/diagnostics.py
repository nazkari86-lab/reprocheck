"""Exploratory controls added after inspection, using the full raw-data replay."""

import argparse
import json
from pathlib import Path

import numpy as np
from scipy.stats import binom
from sources import ROOT, dump, inputs, require

from verify_offline import edges


def simulate(matrix, flags, ordered, pairs, threshold):
    # Recompute the adaptive schedule using threshold lookup. A global union
    # measures distinct rows needed by the separate requests with cached labels.
    support = matrix.sum(axis=1)
    seen = np.zeros(len(matrix), dtype=bool)
    included = set(ordered[:158])
    total = 0
    for k, r in enumerate(pairs):
        (
            i,
            j,
            a,
            b,
            da,
            db,
            original,
            final,
            dist,
            minimum,
            index,
            direction,
            adaptive,
            committee,
        ) = r
        left, right = matrix[:, i], matrix[:, j]
        ids = np.flatnonzero(left != right)
        L = left[ids]
        dropped = flags[ids]
        require(
            (int(L.sum()), int((~L).sum()), int((L & dropped).sum()), int((~L & dropped).sum()))
            == (a, b, da, db),
            "raw counts",
        )
        # Compare original and direction-first orders by vectorized prefix decisions.
        yes = (a >= b) == bool(original)
        fixed = np.r_[np.flatnonzero(L == yes), np.flatnonzero(L != yes)]

        def check_static(take, expected):
            q, omit = L[take], dropped[take]
            x, y = np.cumsum(q & ~omit), np.cumsum(~q & ~omit)
            u, v = a - np.cumsum(q & omit), b - np.cumsum(~q & omit)
            certain = (
                (x >= threshold[v])
                | (y >= threshold[u])
                | ((u < threshold[y]) & (v < threshold[x]))
            )
            require(
                np.all(certain == (np.arange(len(ids)) + 1 >= expected)), "static stopping mismatch"
            )

        check_static(slice(None), index)
        check_static(fixed, direction)
        for informed in (False, True):
            order = ids
            if informed:
                order = ids[np.argsort(-support[ids], kind="stable")]
            favor = order[left[order]]
            oppose = order[right[order]]
            u, v, x, y, s, t = a, b, 0, 0, 0, 0
            while (
                x < threshold[v] and y < threshold[u] and (u >= threshold[y] or v >= threshold[x])
            ):
                if u >= threshold[v] or v >= threshold[u]:
                    choose_left = u >= threshold[v]
                else:
                    choose_left = v >= threshold[x] and (v > u or u < threshold[y])
                if choose_left:
                    if flags[favor[s]]:
                        u -= 1
                    else:
                        x += 1
                    s += 1
                else:
                    if flags[oppose[t]]:
                        v -= 1
                    else:
                        y += 1
                    t += 1
            require((s + t) == (committee if informed else adaptive), "adaptive stopping mismatch")
            require((x >= threshold[v] or y >= threshold[u]) == final, "adaptive decision")
            if informed and k in included:
                seen[favor[:s]] = True
                seen[oppose[:t]] = True
                total += s + t
    return {
        "distinct_rows_for_158_separate_certificates": int(seen.sum()),
        "sum_of_158_separate_costs": int(total),
    }


def run(raw):
    panels, rules, _ = inputs(raw)
    threshold = np.array(edges(10000)[1])
    report = {}
    for panel, matrix in panels.items():
        for rule, flags in rules.items():
            key = panel + "-" + rule
            pairs = json.loads((ROOT / "results" / (key + ".json")).read_text())
            rank = pairs["ranked"]
            values = pairs["values"]
            v = np.array(values, dtype=int)
            a, b = v[:, 2], v[:, 3]
            changed = v[:, 6] != v[:, 7]
            original = np.minimum(1, 2 * binom.cdf(np.minimum(a, b), a + b, 0.5))
            final = np.minimum(
                1,
                2 * binom.cdf(np.minimum(a - v[:, 4], b - v[:, 5]), a + b - v[:, 4] - v[:, 5], 0.5),
            )
            require(
                np.array_equal(original <= 0.05, v[:, 6])
                and np.array_equal(final <= 0.05, v[:, 7]),
                "p mismatch",
            )

            def compare(order):
                hits = changed[order]
                return {
                    "top_158": int(hits[:158].sum()),
                    "top_32": int(hits[:32].sum()),
                    "last_changed_rank": int(np.flatnonzero(hits)[-1]) + 1,
                    "mean_rank": round(float(np.mean(np.flatnonzero(hits) + 1)), 4),
                }

            orders = {
                "distance": rank,
                "p_proximity": np.argsort(abs(original - 0.05), kind="stable"),
                "log_p_proximity": np.argsort(
                    abs(np.log(np.maximum(original, 1e-300) / 0.05)), kind="stable"
                ),
                "absolute_gap": np.argsort(abs(a - b), kind="stable"),
            }
            report[key] = {
                "comparators": {k: compare(order) for k, order in orders.items()},
                **simulate(matrix, flags, rank, values, threshold),
            }
            print(key, report[key], flush=True)
    dump("diagnostics", report)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--raw", type=Path, required=True)
    run(parser.parse_args().raw)
