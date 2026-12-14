"""Exploratory sensitivity analyses. Keep the registered cohorts unchanged."""

from __future__ import annotations

import argparse
import json
from collections import Counter
from fractions import Fraction
from itertools import combinations, product
from pathlib import Path
from statistics import mean

import pyarrow.parquet as pq
from check_small import oracle
from evaluate import hc2_tasks, llm_tasks, permutation, random_stop
from fetch import ROOT, SOURCES

from reprocheck.paired import Margins, exact_p
from reprocheck.paired_missing import PartialPairs


def check_missing():
    # Independent enumeration of every completion of up to four partial rows.
    checked = 0
    for n in range(1, 5):
        for flat in product((0, 1, None), repeat=2 * n):
            paired = PartialPairs.from_rows(zip(flat[::2], flat[1::2]))
            values = []
            for fill in product((0, 1), repeat=flat.count(None)):
                it = iter(fill)
                complete = [x if x is not None else next(it) for x in flat]
                rows = list(zip(complete[::2], complete[1::2]))
                values.append(oracle(rows.count((1, 0)), rows.count((0, 1))))
            low, high = paired.limits()
            assert oracle(*low) == min(values) and oracle(*high) == max(values)
            checked += 1
    return checked


def missing_scores(spec):
    details = {}
    counts = Counter()
    for name in spec["benchmarks"]:
        data = pq.read_table(SOURCES / f"scores/{name}.parquet").to_pydict()
        data.pop("item_key")
        scores = {k: [int(x) if x is not None else None for x in v] for k, v in data.items()}
        assert all(set(v) <= {0, 1, None} for v in data.values())
        cases = []
        for a, b in combinations(sorted(scores), 2):
            if None not in scores[a] and None not in scores[b]:
                continue
            pairs = PartialPairs.from_rows(zip(scores[a], scores[b], strict=True))
            result = pairs.analyze("0.05")
            complete_reject = exact_p(pairs.a_only, pairs.b_only) <= Fraction(1, 20)
            counts[result["decision"]] += 1
            if result["decision"] == "undetermined" and complete_reject:
                counts["undetermined_after_complete_case_rejection"] += 1
            cases.append(
                [
                    a,
                    b,
                    pairs.a_only,
                    pairs.b_only,
                    pairs.possible_a,
                    pairs.possible_b,
                    pairs.either,
                    result["decision"],
                    complete_reject,
                ]
            )
        details[name] = cases
    return details, dict(counts)


def single_model(tasks):
    # Pre-sort by the less frequent outcome of a single model, without consulting
    # its partner. Give this comparator the better of A and B for each pair.
    detail = {}
    for task in tasks:
        random_orders = [permutation(task, s) for s in range(8)]
        orders = {}
        for name, vector in task.data.items():
            rare = int(2 * sum(vector) < len(vector))
            orders[name] = [
                sorted(order, key=lambda i: vector[i] != rare) for order in random_orders
            ]
        costs = []
        for a, b in combinations(sorted(task.data), 2):
            if task.truth and task.truth[a] != task.truth[b]:
                continue
            va, vb = task.data[a], task.data[b]
            m = Margins(len(va), sum(va), sum(vb))
            cut = m.threshold(Fraction(1, 20))
            if m.decide(cut) != "undetermined":
                continue
            cells = bytes(2 * x + y for x, y in zip(va, vb, strict=True))
            best = m.minimum(cut, cells.count(3) >= cut)[1]
            baseline = min(
                mean(random_stop(cells, order, cut, m) for order in orders[k]) for k in (a, b)
            )
            assert baseline >= best
            costs.append((baseline - best) / m.n)
        if costs:
            detail[task.name] = mean(costs)
    return {"tasks": detail, "macro_gain": mean(detail.values())}


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--hc2", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    spec = json.loads((ROOT / "protocol.json").read_text())
    checks = check_missing()
    llm = single_model(llm_tasks(spec))
    hc2 = single_model(hc2_tasks(args.hc2))
    missing, totals = missing_scores(spec)
    summary = {
        "small_missing_cases": checks,
        "missing": totals,
        "single_model": {"llm": llm, "hc2": hc2},
    }
    print(json.dumps(summary, indent=2))
    args.output.mkdir(parents=True, exist_ok=True)
    for name, obj in (("sensitivity", summary), ("unscored", missing)):
        (args.output / (name + ".json")).write_text(
            json.dumps(obj, sort_keys=True, separators=(",", ":")) + "\n"
        )
