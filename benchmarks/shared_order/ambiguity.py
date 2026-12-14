"""Exact counterfactual minimum for a small public deficit vector.

A hidden salt/hash is treated as binding, never as a query about the flag.
Completions in this calculation satisfy the counts and all revealed flags.
No hypothetical flag is claimed to open an actual hash.
"""

from math import prod

import numpy as np

from reprocheck.batch_order import Cover, build, extremes
from reprocheck.public_review import require, indices


def choices(view: Cover, b, active):
    p = view.panel
    mask = p.batches[b]
    k = p.counts[b]
    if b in view.opened:
        gain = tuple(view.gain[j][b] for j in active)
        return {gain: None} if any(gain) else {}
    # DP over items inside one unknown batch. Keep one local witness per
    # (number dropped, vector of removed score differences).
    sides = [view.claims[j][:2] for j in active]
    base = []
    for i, j in sides:
        x = mask & p.columns[i]
        y = mask & p.columns[j]
        base.append(extremes((x & ~y).bit_count(), (y & ~x).bit_count(), mask.bit_count(), k)[1])
    states = [{} for _ in range(k + 1)]
    states[0][tuple(base)] = 0
    for t, r in enumerate(indices(mask)):
        v = [((p.columns[i] >> r) & 1) - ((p.columns[j] >> r) & 1) for i, j in sides]
        for n in range(min(k, t + 1), 0, -1):
            for u, bits in states[n - 1].items():
                key = tuple(a - z for a, z in zip(u, v))
                states[n].setdefault(key, bits | (1 << r))
    # An option with no larger gain on any active claim can be discarded.
    frontier = {}
    for vec in sorted(states[k], key=sum, reverse=True):
        if any(vec) and not any(all(z >= v for z, v in zip(old, vec)) for old in frontier):
            frontier[vec] = states[k][vec]
    return frontier


def exact(view: Cover, opened_flags):
    active = [j for j, d in enumerate(view.demand) if d]
    goal = tuple(view.demand[j] for j in active)
    p = view.panel
    dims = tuple(x + 1 for x in goal)
    require(
        0 < len(goal) <= 6 and prod(dims) <= 1500000 and sum(p.prices) < 30000, "small problem only"
    )
    require(opened_flags & ~sum(p.batches[b] for b in view.opened) == 0, "unopened inputs")
    # dp[d] is minimum spent to cover at least d. All branches for one
    # batch must read from the PREVIOUS stage. Every price counts once.
    dp = np.full(dims, 30000, dtype=np.int32)
    dp[(0,) * len(goal)] = 0
    history = []
    sizes = p.prices
    for b, k in enumerate(p.counts):
        if not k:
            continue
        options = choices(view, b, active)
        if not options:
            continue
        history.append((b, dp, options))
        after = dp.copy()
        for vec in options:
            args = np.ix_(*(np.maximum(0, np.arange(n) - g) for n, g in zip(dims, vec)))
            np.minimum(after, dp[args] + sizes[b], out=after)
        dp = after
    minimum = int(dp[goal])
    require(minimum < 30000, "no compatible proof")
    paid = minimum
    target = goal
    alternative = set()
    used = []
    flags = opened_flags
    for b, old, options in reversed(history):
        if old[target] == paid:
            continue
        for vec, extra in options.items():
            next_target = tuple(max(0, d - g) for d, g in zip(target, vec))
            if old[next_target] + sizes[b] == paid:
                if extra is not None:
                    require(
                        extra.bit_count() == p.counts[b] and not extra & ~p.batches[b],
                        "wrong flags",
                    )
                    flags |= extra
                    used.append([b, list(indices(extra))])
                alternative.add(b)
                paid -= sizes[b]
                target = next_target
                break
        else:
            raise ValueError("backtrack")
    alt = build(p, view.claims, flags, alternative)
    require(
        paid == 0
        and not any(target)
        and alt.valid(alternative)
        and alt.cost(alternative) == minimum,
        "invalid compatible witness",
    )
    return {
        "minimum": minimum,
        "deficits": goal,
        "states_per_layer": prod(dims),
        "opened": sorted(alternative),
        "hypothetical_flags": sorted(used),
        "new_batches": len(used),
        "omitted_batches": len(view.opened - alternative),
        "largest_menu": max((len(t[2]) for t in history), default=0),
    }
