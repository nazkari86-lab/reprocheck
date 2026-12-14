"""Compare the minimum witness, random inspection and full-data decisions."""

from __future__ import annotations

import argparse
import csv
import hashlib
import json
import re
from collections import Counter, defaultdict
from dataclasses import dataclass, field
from fractions import Fraction
from itertools import combinations
from pathlib import Path
from statistics import mean
from zipfile import ZipFile

import pyarrow.parquet as pq
from check_small import run as exhaustive
from fetch import ROOT, SOURCES, digest
from scipy.stats import binomtest

from reprocheck.paired import Margins


@dataclass
class Task:
    name: str
    ids: list[str]
    data: dict[str, list[int]] = field(default_factory=dict)
    excluded: dict[str, str] = field(default_factory=dict)
    truth: dict[str, list[float]] = field(default_factory=dict)
    checks: dict[str, str] = field(default_factory=dict)
    differences: dict[str, dict] = field(default_factory=dict)

    def compare(self, model, reported):
        observed = sum(self.data[model]) / len(self.ids)
        if reported is None:
            self.checks[model] = "no_same_name_aggregate"
        elif abs(reported - observed) <= 1e-9:
            self.checks[model] = "match"
        else:
            self.checks[model] = "different"
            self.differences[model] = {"aggregate": reported, "item_mean": observed}


def llm_tasks(spec):
    lock = json.loads((ROOT / "sources.lock.json").read_text())
    for name, expected in lock.items():
        if digest(SOURCES / name) != expected:
            raise ValueError(f"Changed source {name}")
    scores = pq.read_table(SOURCES / "aggregate/model_scores.parquet").to_pylist()
    aggregate = {row["model"]: row for row in scores}
    assert len(scores) == len(aggregate)
    for name in spec["benchmarks"]:
        table = pq.read_table(SOURCES / f"scores/{name}.parquet").to_pydict()
        ids = table.pop("item_key")
        assert all(isinstance(key, str) for key in ids) and len(set(ids)) == len(ids)
        task = Task(name, ids)
        for model, column in table.items():
            if None in column:
                task.excluded[model] = "missing item"
            elif not set(column) <= {0, 1}:
                task.excluded[model] = "nonbinary score"
            else:
                task.data[model] = list(map(int, column))
                task.compare(model, aggregate[model].get(name))
        yield task


def hc2_tasks(archive):
    spec = json.loads((ROOT / "replication.json").read_text())
    if archive.stat().st_size != spec["expected_size"]:
        raise ValueError("HC2 archive size differs from the registered size")
    lock = ROOT / "hc2.lock.json"
    observed = {"archive_sha256": digest(archive), "files": {}}
    if (
        lock.exists()
        and json.loads(lock.read_text())["archive_sha256"] != observed["archive_sha256"]
    ):
        raise ValueError("HC2 archive digest differs")
    items = defaultdict(dict)
    with ZipFile(archive) as z:
        for path in sorted(z.namelist()):
            m = re.fullmatch(
                r"FullMultivariateResults/([^/]+)/Predictions/([^/]+)/testFold0.csv", path
            )
            if m:
                method, dataset = m.groups()
                assert method not in items[dataset]
                items[dataset][method] = path
        methods = sorted({m for group in items.values() for m in group})
        assert len(items) == 26 and len(methods) == 9
        for name, group in sorted(items.items()):
            task = Task(name, [])
            for model in methods:
                if model not in group:
                    task.excluded[model] = "missing file"
                    continue
                raw = z.read(group[model])
                observed["files"][group[model]] = hashlib.sha256(raw).hexdigest()
                try:
                    rows = list(csv.reader(raw.decode("utf-8-sig").splitlines()))
                    reported = float(rows[2][0])
                    labels = [float(r[0]) for r in rows[3:] if r]
                    preds = [float(r[1]) for r in rows[3:] if r]
                    if not labels or not all(x.is_integer() for x in labels + preds):
                        raise ValueError("invalid labels")
                    if task.ids and len(task.ids) != len(labels):
                        raise ValueError("test lengths differ")
                except (ValueError, IndexError, csv.Error) as exc:
                    task.excluded[model] = f"malformed file: {exc}"
                    continue
                task.ids = [str(i) for i in range(len(labels))]
                task.truth[model] = labels
                task.data[model] = [int(a == b) for a, b in zip(labels, preds)]
                task.compare(model, reported)
            yield task
    if lock.exists():
        assert json.loads(lock.read_text()) == observed
    else:
        lock.write_text(json.dumps(observed, indent=2, sort_keys=True) + "\n")


def permutation(task, seed):
    def key(i):
        value = json.dumps([task.name, seed, task.ids[i]], separators=(",", ":"))
        return hashlib.sha256(value.encode()).digest(), task.ids[i]

    return sorted(range(len(task.ids)), key=key)


def random_stop(cells, order, cut, margins):
    # Invert the rows in the revealed prefix directly. Both possible verdicts
    # must still occur in completions of the immediately preceding prefix.
    both = neither = only_a = only_b = 0
    for step, i in enumerate(order, 1):
        code = cells[i]
        if code == 0:
            neither += 1
        elif code == 3:
            both += 1
        elif code == 1:
            only_b += 1
        else:
            only_a += 1
        if (
            max(both, margins.a + margins.b - margins.n + neither) >= cut
            or min(margins.a - only_a, margins.b - only_b) < cut
        ):
            return step
    raise AssertionError("full sequence left a decision unresolved")


def evaluate_pair(a, b, orders):
    cells = bytes(2 * x + y for x, y in zip(a, b, strict=True))
    m = Margins(len(a), sum(a), sum(b))
    z = cells.count(3)
    discordant = cells.count(1) + cells.count(2)
    ref = binomtest(cells.count(1), discordant).pvalue if discordant else 1.0
    assert abs(float(m.p(z)) - ref) < 1e-11
    result = {"counts": [cells.count(c) for c in range(4)]}
    for level in ("0.05", "0.01"):
        cut = m.threshold(Fraction(level))
        reject = bool(ref <= float(level))
        assert (z >= cut) == reject
        cell, cost = m.minimum(cut, reject)
        assert 0 <= cost <= cells.count(cell)
        visible = tuple(cost if c == cell else 0 for c in range(4))
        verdict = m.decide(cut, visible)
        assert verdict == ("reject" if reject else "retain")
        if cost:
            less = tuple(cost - 1 if c == cell else 0 for c in range(4))
            assert m.decide(cut, less) == "undetermined"
        stops = [random_stop(cells, order, cut, m) for order in orders] if cost else [0] * 8
        assert min(stops) >= cost
        result[level] = {"reject": reject, "minimum": cost, "prefix": stops}
    return result


def summary(records, n, level):
    cases = [r[level] for r in records]
    ambiguous = [r for r in cases if r["minimum"]]
    result = {
        "evaluated": len(cases),
        "ambiguous": len(ambiguous),
        "ambiguous_reject": sum(r["reject"] for r in ambiguous),
        "resolved_by_margins": len(cases) - len(ambiguous),
        "full_reject": sum(r["reject"] for r in cases),
    }
    if ambiguous:
        optimal = mean(r["minimum"] for r in ambiguous) / n
        random = mean(mean(r["prefix"]) for r in ambiguous) / n
        result.update(minimum_fraction=optimal, random_fraction=random, gain=random - optimal)
    return result


def evaluate(tasks, output):
    population = {}
    for task in tasks:
        orders = [permutation(task, seed) for seed in range(8)]
        records = []
        invalid = []
        models = sorted(task.data)
        for i, j in combinations(range(len(models)), 2):
            a, b = models[i], models[j]
            if task.truth and task.truth[a] != task.truth[b]:
                invalid.append([a, b])
                continue
            records.append({"models": [i, j], **evaluate_pair(task.data[a], task.data[b], orders)})
        total = len(models) + len(task.excluded)
        population[task.name] = {
            "n": len(task.ids),
            "models": models,
            "excluded": task.excluded,
            "unmatched_labels": invalid,
            "expected_pairs": total * (total - 1) // 2,
            "aggregate_checks": dict(Counter(task.checks.values())),
            "aggregate_differences": task.differences,
            "pairs": records,
            "levels": {k: summary(records, len(task.ids), k) for k in ("0.05", "0.01")},
        }
        print(task.name, len(task.ids), len(records), len(invalid), flush=True)
    totals = {
        "expected_pairs": sum(t["expected_pairs"] for t in population.values()),
        "aggregate_checks": dict(
            sum((Counter(t["aggregate_checks"]) for t in population.values()), Counter())
        ),
    }
    for level in ("0.05", "0.01"):
        groups = [task["levels"][level] for task in population.values()]
        eligible = [r for r in groups if r["ambiguous"]]
        totals[level] = {
            k: sum(r[k] for r in groups)
            for k in (
                "evaluated",
                "ambiguous",
                "ambiguous_reject",
                "resolved_by_margins",
                "full_reject",
            )
        }
        totals[level]["eligible_tasks"] = len(eligible)
        if eligible:
            for metric in ("minimum_fraction", "random_fraction", "gain"):
                totals[level][metric] = mean(r[metric] for r in eligible)
    print(json.dumps(totals, indent=2))
    output.mkdir(parents=True, exist_ok=True)
    for name, payload in (("summary", totals), ("pairs", population)):
        (output / (name + ".json")).write_text(
            json.dumps(payload, sort_keys=True, separators=(",", ":"), allow_nan=False) + "\n"
        )


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--hc2", type=Path)
    parser.add_argument("--output", required=True, type=Path)
    args = parser.parse_args()
    print(exhaustive(), flush=True)
    cohort = (
        hc2_tasks(args.hc2)
        if args.hc2
        else llm_tasks(json.loads((ROOT / "protocol.json").read_text()))
    )
    evaluate(cohort, args.output)
