"""Exact replay of hindsight benchmarks. A solver exit code is never proof."""

import argparse
import json
import sys

from panel import COHORTS, POLICIES, HERE, Panel, load, require, save
from reprocheck.batch_order import Cover, assertions, build, cheapest, greedy
from reprocheck.live_rank import inspect
from reprocheck.order_proof import lower_bounds

sys.path.insert(0, str(HERE.parent / "shared_order"))
from inputs import case, counts  # noqa: E402
from replay import certificate  # noqa: E402


def problem(panel, n, truth, k):
    p = Panel(panel.columns, [1 << i for i in range(n)], [])
    claims = assertions(p.ranking(truth, k), len(p.columns), k)
    lows = []
    gains = []
    for a, b, t in claims:
        x, y = p.columns[a], p.columns[b]
        pos = x & ~y
        neg = y & ~x
        lows.append(-neg.bit_count())
        good = (pos & ~truth) | (neg & truth)
        gains.append([(good >> i) & 1 for i in range(n)])
    return Cover(
        p, claims, lows, [q[2] - low for low, q in zip(lows, claims)], gains, [], set(range(n))
    )


def separate(c):
    union = set()
    for row, d in zip(c.gain, c.demand):
        union.update(cheapest(row, c.panel.prices, d)[1])
    require(c.valid(union), "bad union")
    return union


def batch(c, truth, record):
    opened = set(record["opened"])
    require(c.valid(opened), "invalid shared proof")
    known = truth & sum(c.panel.batches[b] for b in opened)
    public = build(c.panel, c.claims, known, opened)
    one, relaxed, joint = lower_bounds(public, record["weights"])
    upper = c.cost(opened)
    lower = max(joint, certificate(c, record["tree"]))
    union = separate(c)
    require(
        one <= relaxed <= joint <= lower <= upper <= c.cost(union) and public.valid(opened),
        "batch bounds",
    )
    return {
        "separate": c.cost(union),
        "greedy": c.cost(greedy(c)),
        "upper": upper,
        "lower": lower,
        "public": joint,
        "public_relaxed": relaxed,
        "single": one,
        "pairs": counts(c.panel, truth),
    }


def row(c, truth, record, k):
    picked = record["opened"]
    require(
        len(set(picked)) == len(picked) and set(picked) <= c.opened and c.valid(set(picked)),
        "invalid row proof",
    )
    seen = sum(1 << i for i in picked)
    state = inspect(c.panel, len(c.opened), k, seen, truth & seen)
    require(
        not state.pending() and [q.lower for q in state.claims] == c.guaranteed(set(picked)),
        "wrong margins",
    )
    lower = certificate(c, record["tree"])
    require(max(c.demand) <= lower <= len(picked), "bad bounds")
    return {"upper": len(picked), "lower": lower}


def check(solutions):
    data = {"batch": {}, "hindsight": {}}
    online = json.loads((HERE / "online.json").read_bytes())
    for group in COHORTS:
        for policy in POLICIES:
            p, ids, t, names = load(group, policy)
            key = f"{group}-{policy}"
            _, c = case(p, t, 5)
            record = batch(c, t, solutions["batch"][key])
            data["batch"][key] = record
            print(
                key,
                record["separate"],
                record["greedy"],
                record["lower"],
                record["upper"],
                record["public"],
                flush=True,
            )
            for k in (5, 1, 10):
                name = f"{key}-{k}"
                c = problem(p, len(ids), t, k)
                bounds = row(c, t, solutions["hindsight"][name], k)
                data["hindsight"][name] = bounds
                require(
                    bounds["upper"] <= min(online[name]["costs"].values()), "forgot online witness"
                )
                print(name, bounds["lower"], bounds["upper"], flush=True)
    return data


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--create", action="store_true")
    args = ap.parse_args()
    save("bounds", check(json.loads((HERE / "proofs.json").read_bytes())), args.create)
