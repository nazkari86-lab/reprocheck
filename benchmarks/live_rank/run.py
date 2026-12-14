"""Replay active review against an oracle that answers one index at a time."""

import argparse
from hashlib import sha256
from statistics import median

from panel import COHORTS, POLICIES, load, require, save
from reprocheck.batch_order import Panel
from reprocheck.live_rank import inspect, propose
from reprocheck.public_review import indices


def active(panel, n, k, ask, equal=False, schedule=()):
    seen = out = 0
    path = []
    steps = iter(schedule)
    while True:
        state = inspect(panel, n, k, seen, out)
        if not state.pending():
            return path
        i = next(steps, None)
        if i is None:
            i = propose(state, equal)
        require(i is not None and not (seen >> i) & 1, "no new choice")
        path.append(i)
        seen |= 1 << i
        if ask(i):
            out |= 1 << i


def fixed(panel, n, k, flags, schedule):
    # Certification is monotone under additional truthful openings.
    def valid(t):
        seen = sum(1 << i for i in schedule[:t])
        return not inspect(panel, n, k, seen, seen & flags).pending()

    a, b = -1, n
    while b - a > 1:
        mid = (a + b) // 2
        if valid(mid):
            b = mid
        else:
            a = mid
    require(valid(b) and (b == 0 or not valid(b - 1)), "stopping point")
    return b


def summary(panel, ids, truth, k):
    # The decision engine sees only the score columns.
    n = len(ids)
    p = Panel(panel.columns, [], [])
    order = p.ranking(truth, k)
    before = p.ranking(0, k)
    m = len(p.columns)

    def ask(i):
        return (truth >> i) & 1

    static = active(p, n, k, lambda _: 0)
    hits = [sum((c >> i) & 1 for c in p.columns) for i in range(n)]
    spread = sorted(range(n), key=lambda i: -hits[i] * (m - hits[i]))
    traces = {
        "pivot": active(p, n, k, ask),
        "equal": active(p, n, k, ask, True),
        "static": active(p, n, k, ask, schedule=static),
        "spread": spread[: fixed(p, n, k, truth, spread)],
    }
    for path in traces.values():
        mask = sum(1 << i for i in path)
        require(
            inspect(p, n, k, mask, truth & mask).groups == order
            and not inspect(p, n, k, mask, truth & mask).pending(),
            "invalid stop",
        )
        if path:
            prev = mask ^ (1 << path[-1])
            require(inspect(p, n, k, prev, truth & prev).pending(), "late stop")
    random = []
    for seed in range(32):
        seq = sorted(range(n), key=lambda i: sha256(f"{seed}/{ids[i]}".encode()).digest())
        random.append(fixed(p, n, k, truth, seq))
    prices = {key: len(path) for key, path in traces.items()}
    path = traces["pivot"]
    last = None
    if path:
        seen = sum(1 << i for i in path[:-1])
        prior = inspect(p, n, k, seen, seen & truth)
        q = prior.pending()[0]
        other = p.ranking((seen & truth) | q.positive, k)
        require(other != prior.groups, "same comparison")
        last = {
            "if_kept": prior.groups,
            "other": other,
            "also_drop": list(indices(q.positive)),
            "a": q.a,
            "b": q.b,
            "minimum": q.lower,
        }
    return {
        "order": order,
        "original": before,
        "costs": prices,
        "pivot_beats_both": prices["pivot"] < min(prices["equal"], prices["static"]),
        "random": random,
        "random_median": median(random),
        "last": last,
        "paths": traces,
        "path_sha256": sha256(",".join(str(ids[i]) for i in path).encode()).hexdigest(),
    }


def main():
    result = {}
    for group in COHORTS:
        for policy in POLICIES:
            p, ids, flags, names = load(group, policy)
            for k in [5, 1, 10]:
                key = f"{group}-{policy}-{k}"
                row = summary(p, ids, flags, k)
                print(
                    key,
                    row["costs"],
                    row["random_median"],
                    row["order"],
                    row["path_sha256"][:10],
                    flush=True,
                )
                result[key] = row
    return result


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--create", action="store_true")
    args = ap.parse_args()
    save("online", main(), args.create)
