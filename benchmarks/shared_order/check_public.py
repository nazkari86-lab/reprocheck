"""Standalone reader for the released five-place, 42-model case. Python 3.11+ only."""

import argparse
import csv
import io
import json
import re
from collections import defaultdict
from hashlib import sha256
from pathlib import Path


def demand(ok, msg):
    if not ok:
        raise ValueError(msg)


def hexbytes(x, n):
    demand(type(x) is str and re.fullmatch("[a-f0-9]{" + str(2 * n) + "}", x), "bad hex")
    return bytes.fromhex(x)


def read(path):
    def unique(pairs):
        out = dict(pairs)
        demand(len(out) == len(pairs), "repeated field")
        return out

    return json.loads(path.read_bytes(), object_pairs_hook=unique)


def openings(path, groups, counts, root):
    data = read(path)
    demand(set(data) == {"rows", "frontier", "open", "weights"}, "proof fields")
    subset = data["open"]
    demand(
        type(subset) is list
        and all(type(b) is int and 0 <= b < len(groups) for b in subset)
        and sorted(set(subset)) == subset,
        "invalid batch selection",
    )
    expected = sorted(i for b in subset for i in groups[b])
    leaves = {}
    truth = {}
    for i, record in zip(expected, data["rows"], strict=True):
        idx, flag, nonce = record
        demand(
            type(idx) is int and idx == i and type(flag) is int and flag in (0, 1),
            "invalid opening",
        )
        leaves[i] = sha256(
            bytes([0]) + i.to_bytes(4, "big") + bytes([flag]) + hexbytes(nonce, 16)
        ).digest()
        truth[i] = flag
    for b in subset:
        demand(sum(truth[i] for i in groups[b]) == counts[b], "count disagreement")
    siblings = iter(data["frontier"])
    n = sum(map(len, groups))
    while n > 1:
        parents = {}
        for j in sorted({i // 2 for i in leaves}):
            a = leaves[2 * j] if 2 * j in leaves else hexbytes(next(siblings, None), 32)
            if 2 * j + 1 < n:
                b = leaves[2 * j + 1] if 2 * j + 1 in leaves else hexbytes(next(siblings, None), 32)
                parents[j] = sha256(bytes([1]) + a + b).digest()
            else:
                parents[j] = a
        leaves = parents
        n = (n + 1) // 2
    demand(not list(siblings) and leaves == {0: hexbytes(root, 32)}, "bad authentication")
    return truth, data["weights"]


def scalar(costs, capacity, need):
    # Pareto compression over attainable gains rather than a price-indexed table.
    best = {0: 0}
    for cost, weight in zip(costs, capacity, strict=True):
        if not weight:
            continue
        for g, p in list(best.items()):
            reached = min(need, g + weight)
            best[reached] = min(best.get(reached, 10**9), cost + p)
        frontier = {}
        last = 10**9
        for g in sorted(best, reverse=True):
            if best[g] < last:
                last = best[g]
                frontier[g] = last
        best = frontier
    demand(need in best, "infeasible price test")
    return best[need]


def evaluate(groups, counts, deltas, truth, weights):
    nclaims = len(deltas)
    floor = [sum(v) for v in deltas]
    choices = []
    for rows, k in zip(groups, counts, strict=True):
        high = [sum(sorted((t[i] for i in rows), reverse=True)[:k]) for t in deltas]
        floor = [a - b for a, b in zip(floor, high)]
        known = rows[0] in truth
        fixed = (
            [h - sum(t[i] * truth[i] for i in rows) for h, t in zip(high, deltas)]
            if known
            else None
        )
        choices.append((rows, k, high, fixed))
    for j, start in enumerate(floor):
        demand(
            start + sum(fixed[j] for _, _, _, fixed in choices if fixed is not None) >= 1,
            "order unproven",
        )
    deficits = [max(0, 1 - x) for x in floor]
    needed = [j for j, d in enumerate(deficits) if d]
    demand(type(weights) is list and len(weights) <= 12, "price count")
    all_prices = [[int(i == j) for i in range(nclaims)] for j in needed] + weights
    answer = 0
    for w in all_prices:
        demand(
            type(w) is list
            and len(w) == nclaims
            and all(type(x) is int and 0 <= x <= 10**12 for x in w)
            and any(w),
            "bad prices",
        )
        goal = sum(a * b for a, b in zip(w, deficits))
        if not goal:
            continue
        caps = []
        for rows, k, high, fixed in choices:
            if fixed is not None:
                caps.append(sum(x * y for x, y in zip(w, fixed)))
            elif k:
                scores = [sum(z * v[i] for z, v in zip(w, deltas)) for i in rows]
                caps.append(sum(x * y for x, y in zip(w, high)) - sum(sorted(scores)[:k]))
            else:
                caps.append(0)
        answer = max(answer, scalar(list(map(len, groups)), caps, goal))
    return answer


def verify(root, pin, supplement=None):
    path = root / "order"
    blob = (root / "scores.csv").read_bytes()
    anchor = read(path / "anchor.json")
    demand(sha256((path / "anchor.json").read_bytes()).hexdigest() == pin, "untrusted anchor")
    demand(
        anchor["format"] == "reprocheck.batch-order.v1"
        and anchor["policy"] == "wrong_groundtruth"
        and anchor["top"] == 5
        and anchor["scores_sha256"] == sha256(blob).hexdigest(),
        "wrong study",
    )
    reader = csv.reader(io.StringIO(blob.decode(), newline=""), strict=True)
    head = next(reader)
    demand(len(head) == 44 and len(set(head)) == 44 and head[:2] == ["item_id", "batch"], "header")
    batches = defaultdict(list)
    matrix = []
    for i, row in enumerate(reader):
        demand(len(row) == 44 and row[0] == str(i) and set(row[2:]) <= {"0", "1"}, "score row")
        batches[row[1]].append(i)
        matrix.append(list(map(int, row[2:])))
    groups = [batches[s] for s in sorted(batches)]
    counts = anchor["counts"]
    demand(
        len(groups) == len(counts) == 228
        and len(matrix) == 5653
        and all(type(k) is int and 0 <= k <= len(g) for g, k in zip(groups, counts))
        and sum(counts) == 106,
        "panel",
    )
    ranking = anchor["ranking"]
    demand(
        len(ranking) == 5
        and all(
            type(g) is list and len(g) == 1 and type(g[0]) is int and 0 <= g[0] < 42
            for g in ranking
        ),
        "expected five distinct singleton ranks",
    )
    leaders = [g[0] for g in ranking]
    demand(len(set(leaders)) == 5, "duplicate model")
    pairs = list(zip(leaders, leaders[1:])) + [
        (leaders[-1], j) for j in range(42) if j not in leaders
    ]
    deltas = [[row[a] - row[b] for row in matrix] for a, b in pairs]
    truth, prices = openings(path / "proof.json", groups, counts, anchor["root"])
    cost = len(truth)
    low = evaluate(groups, counts, deltas, truth, prices)
    if supplement:
        extra, more = openings(supplement, groups, counts, anchor["root"])
        demand(not truth.keys() & extra.keys() and extra, "repeated evidence")
        truth.update(extra)
        low = max(low, evaluate(groups, counts, deltas, truth, more))
    demand(low <= cost, "contradictory proof")
    return {
        "order": [head[i + 2] for i in leaders],
        "inequalities": len(pairs),
        "opened": cost,
        "lower": low,
        "additional": len(truth) - cost,
        "minimum_proved": cost == low,
    }


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--folder", type=Path, default=Path(__file__).resolve().parent)
    ap.add_argument("--sha256", required=True)
    ap.add_argument("--supplement", type=Path)
    args = ap.parse_args()
    print(json.dumps(verify(args.folder, args.sha256, args.supplement), indent=2))
