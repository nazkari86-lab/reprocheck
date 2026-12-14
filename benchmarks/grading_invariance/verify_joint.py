"""Standalone verification using CSV, integer bitsets and a single dyadic denominator.

No dependencies outside the Python standard library. Run with Python 3.11+.
"""

import argparse
import csv
import json
from collections import defaultdict
from functools import lru_cache
from itertools import combinations
from math import comb
from pathlib import Path


def expect(test, message):
    if not test:
        raise ValueError(message)


def read_rows(path):
    items = set()
    systems = defaultdict(dict)
    groups = defaultdict(lambda: [[], []])
    with path.open(encoding="utf-8-sig", newline="") as f:
        for row in csv.DictReader(f, strict=True):
            i, m, s, x = row["item_id"], row["model_id"], row["score"], row["cleaned_response"]
            expect(i and m and s in ("0", "1") and i not in systems[m], "invalid or duplicate row")
            items.add(i)
            systems[m][i] = int(s)
            if x:
                groups[i, x][int(s)].append(m)
    complete = sorted(m for m, v in systems.items() if v.keys() == items)
    conflicts = [(i, x, groups[i, x]) for i, x in sorted(groups) if all(groups[i, x])]
    expect((len(items), len(complete), len(conflicts)) == (1000, 52, 10), "unexpected cohort")
    positions = {i: 1 << idx for idx, i in enumerate(sorted(items))}
    observed = [sum(positions[i] * s for i, s in systems[m].items()) for m in complete]
    return items, complete, observed, positions, conflicts


def verify(csv_path, folder):
    def load(name):
        return json.loads((folder / (name + ".json")).read_text())

    items, systems, observed, pos, conflicts = read_rows(csv_path)
    summary, details, tables = load("joint"), load("joint-pairs"), load("clarifications")
    pairs = list(combinations(range(len(systems)), 2))
    denominator = 1 << len(items)
    expect(len(pairs) == len(details) == summary["pairs"], "wrong pair count")
    for row, (a, b) in zip(details, pairs):
        expect(row["models"] == [systems[a], systems[b]], "wrong comparison order")
    controls = []
    for j, (i, x, (zeros, ones)) in enumerate(conflicts):
        expect(
            summary["groups"][j]
            == {"bit": j, "item": i, "answer": x, "votes": [len(zeros), len(ones)]},
            "wrong group",
        )
        controls.append((pos[i], [systems.index(m) for m in zeros + ones if m in systems]))
    expect(
        sum(min(map(len, blocks)) for _, _, blocks in conflicts) == summary["fewest_edits"],
        "wrong minimum edit cost",
    )

    @lru_cache(None)
    def probability(d, k):
        # Exact conditional p, multiplied by 2^N. Every discordant count is <= N.
        value = sum(comb(d, t) for t in range(k + 1)) << (len(items) - d + 1)
        return min(denominator, value)

    def decisions(data):
        p = []
        for a, b in pairs:
            diff = data[a] ^ data[b]
            left = (diff & data[a]).bit_count()
            right = diff.bit_count() - left
            p.append(probability(left + right, min(left, right)))
        independent = {i for i, value in enumerate(p) if 20 * value <= denominator}
        adjusted = set()
        for rank, i in enumerate(sorted(range(len(p)), key=p.__getitem__)):
            if 20 * (len(p) - rank) * p[i] > denominator:
                break
            adjusted.add(i)
        return {"individual": independent, "holm": adjusted}

    baseline = decisions(observed)
    matrix = {name: [] for name in baseline}
    for mask in range(1 << len(controls)):
        data = observed.copy()
        for j, (bit, participants) in enumerate(controls):
            for i in participants:
                data[i] = data[i] | bit if mask & (1 << j) else data[i] & ~bit
        for name, changed in decisions(data).items():
            flips = changed ^ baseline[name]
            table = tables[name]
            predicted = {
                i
                for j, i in enumerate(table["columns"])
                if table["difference_masks"][mask] & (1 << j)
            }
            expect(predicted == flips, f"decision mismatch at {name} / {mask}")
            matrix[name].append(frozenset(flips))

    for name, lookup in matrix.items():
        counts = list(map(len, lookup))
        impossible = set.intersection(*map(set, lookup))
        actual = [len(baseline[name]), min(counts), max(counts), len(impossible)]
        expected = [
            summary[name][key]
            for key in (
                "original_rejections",
                "smallest_total_flips",
                "largest_total_flips",
                "original_impossible",
            )
        ]
        expect(actual == expected, f"incorrect summary for {name}")
        # Check every claimed certificate and prove no smaller subset suffices.
        # Group all inputs by identical decision vector and use bitsets of
        # compatible policy indices for each partial assignment.
        n = len(lookup)
        equal = defaultdict(int)
        for mask, row in enumerate(lookup):
            equal[row] |= 1 << mask
        all_bits = (1 << n) - 1
        ones = [sum(1 << i for i in range(n) if i & (1 << j)) for j in range(len(controls))]
        for v, vector in enumerate(lookup):
            forbidden = all_bits ^ equal[vector]
            certificate = tables[name]["minimum_reveal_masks"][v]
            unresolved = [forbidden]
            for j, one in enumerate(ones):
                allowed = one if v & (1 << j) else all_bits ^ one
                unresolved.extend([value & allowed for value in unresolved])
            expect(not unresolved[certificate], "insufficient grade certificate")
            expect(
                min(k.bit_count() for k, bits in enumerate(unresolved) if not bits)
                == certificate.bit_count(),
                "not a minimum grade certificate",
            )
        print(
            name,
            "original rejections",
            actual[0],
            "changed decisions",
            actual[1:3],
            "fixed unavoidable changes",
            actual[3],
            "distinct outcomes",
            len(equal),
        )
    print(
        f"PASS {len(pairs)} pairs x {len(matrix['holm'])} assignments, two decision rules and all minimum certificates"
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--csv", type=Path, default=Path("grades.csv"))
    parser.add_argument("--results", type=Path, default=Path(__file__).resolve().parent / "results")
    args = parser.parse_args()
    verify(args.csv, args.results)
