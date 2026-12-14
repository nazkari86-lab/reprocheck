"""Post hoc sensitivity to score copies, row priorities and tie representatives."""

import argparse
from hashlib import sha256
from statistics import median

from panel import load, mask, Panel, require, save, COHORTS
from run import active, inspect


def permute(values, label, seed):
    if seed is None:
        return list(range(len(values)))
    return sorted(
        range(len(values)), key=lambda i: sha256(f"{label}/{seed}/{values[i]}".encode()).digest()
    )


def evaluate(cols, names, ids, truth, seed):
    rows = permute(ids, "row", seed)
    models = permute(names, "model", seed)
    n = len(ids)
    p = Panel([mask((cols[j] >> i) & 1 for i in rows) for j in models], [], [])
    flags = mask((truth >> i) & 1 for i in rows)
    answer = Panel(cols, [], []).ranking(truth, 5)

    def read(i):
        return (flags >> i) & 1

    schedule = active(p, n, 5, lambda i: 0)
    traces = [
        active(p, n, 5, read),
        active(p, n, 5, read, True),
        active(p, n, 5, read, schedule=schedule),
    ]
    for path in traces:
        seen = sum(1 << i for i in path)
        last = inspect(p, n, 5, seen, flags & seen)
        require(
            not last.pending()
            and [sorted(models[i] for i in group) for group in last.groups] == answer,
            "order changed",
        )
        if path:
            prev = seen ^ (1 << path[-1])
            require(inspect(p, n, 5, prev, flags & prev).pending(), "late decision")
    return list(map(len, traces))


def series(cols, names, ids, truth):
    canonical = evaluate(cols, names, ids, truth, None)
    costs = [evaluate(cols, names, ids, truth, seed) for seed in range(32)]
    compare = [
        [
            sum((row[0] > row[j]) - (row[0] < row[j]) == value for row in costs)
            for value in (-1, 0, 1)
        ]
        for j in (1, 2)
    ]
    spread = [[min(c), median(c), max(c)] for c in zip(*costs)]
    print(canonical, compare, spread, flush=True)
    return {"canonical": canonical, "costs": costs, "win_tie_loss": compare, "range": spread}


def run():
    data = {}
    for group in COHORTS:
        p, ids, t, names = load(group, "unchanged")
        groups = {}
        for i, x in enumerate(p.columns):
            groups.setdefault(x, []).append(i)
        copies = [v for v in groups.values() if len(v) > 1]
        print(group, copies, flush=True)
        data[group] = {"copies": copies, "full": series(p.columns, names, ids, t)}
        if copies:
            data[group]["collapsed"] = series(
                list(groups), [names[v[0]] for v in groups.values()], ids, t
            )
    return data


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--create", action="store_true")
    args = ap.parse_args()
    save("sensitivity", run(), args.create)
