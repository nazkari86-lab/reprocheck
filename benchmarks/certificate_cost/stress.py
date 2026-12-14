"""Sensitivity to retaining two more anonymous sessions, or all sessions."""

import argparse
import itertools
import json
import sys
from collections import Counter
from pathlib import Path

import numpy as np
from scipy.stats import binom
from sources import ROOT, dump, inputs, require

sys.path.insert(0, str(ROOT.parents[1] / "src"))
from reprocheck.review_risk import strength  # noqa: E402


def masks(labels, votes, rejected):
    # Generate only aggregate differences. No participant keys or choices are exported.
    count = 0
    for i, j in itertools.combinations(range(len(rejected)), 2):
        added = rejected[i] + rejected[j]
        require(int(added.sum()) == 400, "wrong restored size")
        count += 1
        yield votes + added
    require(count == 120, "unexpected number of alternatives")
    yield votes + rejected.sum(axis=0)


def hist(values):
    return {str(k): v for k, v in sorted(Counter(values).items())}


def stress(panels, rules, metadata):
    labels, votes, rejected = metadata
    result = {}
    for rule, baseline in rules.items():
        changes = []
        for alternative in masks(labels, votes, rejected):
            support = alternative[np.arange(10000), labels]
            n = alternative.sum(axis=1)
            new = 2 * support < n if rule == "majority" else 5 * support < 4 * n
            changes.append(new.astype(np.int8) - baseline)
        for panel, scores in panels.items():
            key = panel + "-" + rule
            base = scores[~baseline].astype(np.float64)
            wins = base.T @ (1 - base)
            i, j = np.triu_indices(scores.shape[1], 1)

            def test(w):
                x, y = w[i, j].astype(int), w[j, i].astype(int)
                p = 2 * binom.cdf(np.minimum(x, y), x + y, 0.5)
                decisions = np.array(
                    [bool(strength(a, b, 1)) for a, b in zip(x.tolist(), y.tolist(), strict=True)]
                )
                require(np.array_equal(p <= 0.05, decisions), "different exact tests")
                return decisions

            initial = test(wins)
            effects = []
            for delta in changes:
                changed = delta != 0
                sub = scores[changed].astype(np.float64)
                after = wins - (sub * delta[changed, None]).T @ (1 - sub)
                effects.append(test(after) != initial)
            counts = [int(v.sum()) for v in effects]
            touched = [int(np.count_nonzero(delta)) for delta in changes]
            result[key] = {
                "restored_cases": len(effects) - 1,
                "image_change_histogram": hist(touched[:-1]),
                "decision_change_histogram": hist(counts[:-1]),
                "pairs_affected_at_least_once": int(np.any(effects[:-1], axis=0).sum()),
                "pairs_affected_every_time": int(np.all(effects[:-1], axis=0).sum()),
                "restore_all": {"changed_images": touched[-1], "changed_decisions": counts[-1]},
            }
    return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--raw", type=Path, required=True)
    data = stress(*inputs(parser.parse_args().raw))
    dump("stress", data)
    print(json.dumps(data))
