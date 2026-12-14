"""Retrospective audit of exact implications in the older equality outputs."""

from collections import Counter, defaultdict
from hashlib import sha256
from itertools import product
from pathlib import Path
import json

HERE = Path(__file__).resolve().parent
OLD = HERE.parent / "hit_ceiling"


def load(name, digest):
    data = (OLD / name).read_bytes()
    if sha256(data).hexdigest() != digest:
        raise ValueError("changed inputs")
    return json.loads(data)


def risk(counts, questions):
    # A complemented pair of keys always has the same output. Conditional
    # forcing for one revealed label is equivalent to a fixed XOR relation.
    types = [i for i in range(1, 8) if sum(counts[i])]
    sizes = [sum(counts[i]) for i in types]

    def output(t):
        hits = [
            sum(2 * x - c for j, x, c in zip(types, t, sizes, strict=True) if (j >> p) & 1)
            for p in (3, 2, 1, 0)
        ]
        return tuple(hits[a] == hits[b] for a, b in questions)

    actual = output([counts[i][1] for i in types])
    records = defaultdict(list)
    for t in product(*(range(c + 1) for c in sizes)):
        records[output(t)].append(t)

    def forced(group):
        degree = [0] * len(sizes)
        for i, c in enumerate(sizes):
            if c >= 2:
                equal = any(t[i] >= 2 or c - t[i] >= 2 for t in group)
                unequal = any(0 < t[i] < c for t in group)
                if not (equal and unequal):
                    degree[i] += c - 1
            for j in range(i):
                b = sizes[j]
                equal = any((t[i] and t[j]) or (c - t[i] and b - t[j]) for t in group)
                unequal = any((t[i] and b - t[j]) or (c - t[i] and t[j]) for t in group)
                if not (equal and unequal):
                    degree[i] += b
                    degree[j] += c
        return max(degree, default=0)

    by_output = {o: forced(v) for o, v in records.items()}
    return by_output[actual], max(by_output.values())


def main():
    counts = load("counts.json", "7c433382c236c48da06cf307b3c029f76438d318d98cf6cb44129bb2949098e8")
    cert = load(
        "questions.json", "319a90e2a51e0a9498c02fc6cacab438a66520265dcac7e506105cebcaa140de"
    )
    for k in ("0", "1"):
        stats = Counter()
        high = 0
        for name, (c, _) in counts.items():
            qs = cert[name][k][0]
            now, possible = risk(c, qs)
            stats.update(
                dict(
                    active=int(bool(qs)),
                    observed=int(now > 0),
                    possible=int(possible > 0),
                    sum_max=now,
                )
            )
            high = max(high, now)
        print("Prior equality mode", k, dict(stats), "peak", high)


if __name__ == "__main__":
    main()
