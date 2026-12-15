"""Exact vote-split stress tests for the frozen panels. No random draws."""

import argparse
from fractions import Fraction
from functools import cache
from hashlib import sha256
from math import comb, prod
from pathlib import Path
import json

HERE = Path(__file__).resolve().parent
OLD = HERE / "previous" if (HERE / "previous").exists() else HERE.parent / "adaptive_review"
SIZES = (1, 5, 15, 33)
MODES = ("plain", "double", "protected")


def need(b):
    if not b:
        raise ValueError("vote replay mismatch")


def read(folder, name, pin=None):
    raw = (folder / (name + ".json")).read_bytes()
    if pin:
        need(sha256(raw).hexdigest() == pin)
    return json.loads(raw)


@cache
def poly(q, count, drop):
    if count == 0:
        return (1,)
    prev = poly(q, count - 1, max(0, drop - 1))
    out = [0] * (len(prev) + q)
    for j in range(q + 1):
        if (j <= q // 2) == bool(drop):
            for k, v in enumerate(prev):
                out[k + j] += comb(q, j) * v
    return tuple(out)


@cache
def weights(q, support):
    # Number of ways to put the archived supporters in 100 positions,
    # given a particular ORDERED prefix of majority decisions.
    table = {}
    for count in range(4):
        for drops in range(count + 1):
            m = 100 - q * count
            table[count, drops] = sum(
                a * comb(m, support - i)
                for i, a in enumerate(poly(q, count, drops))
                if 0 <= support - i <= m
            )
    for (k, d), v in table.items():
        if k < 3:
            need(v == table[k + 1, d] + table[k + 1, d + 1])
    return table


def signs(events, choice, skip=None):
    result = []
    missing = set()
    for e in events:
        lo = hi = e["gap"]
        for k, d in e["shifts"].items():
            if k == skip or k not in choice:
                lo += min(0, d)
                hi += max(0, d)
            else:
                lo += d * choice[k]
                hi += d * choice[k]
        if (lo > 0) - (lo < 0) != (hi > 0) - (hi < 0):
            missing.update(k for k in e["shifts"] if k not in choice or k == skip)
        result.append((lo > 0) - (lo < 0))
    return missing, tuple(result)


def leaves(plan, old, mode, run):
    events = plan["events"]
    logs = []
    path = []
    seen = {}

    def done():
        unseen, value = signs(events, seen)
        need(not unseen)
        if run is not None and mode == "protected":
            out = run(plan, path)
            need(out["phase"] == "done" and out["values"] == seen)
        raw = {}
        for k, v in path:
            count, drop = raw.get(k, (0, 0))
            raw[k] = (count + 1, drop + v)
        logs.append((len(path), value, raw))

    def repair():
        need_set, _ = signs(events, seen)
        if not need_set:
            done()
            return
        k = min(need_set)
        for v in [False, True]:
            path.append([k, v])
            seen[k] = v
            repair()
            path.pop()
            del seen[k]

    def confirm(keys):
        if not keys:
            done()
            return
        k = keys[0]
        first = seen[k]
        path.append([k, first])
        confirm(keys[1:])
        path.pop()
        path.append([k, not first])
        for v in [False, True]:
            path.append([k, v])
            seen[k] = v
            repair()
            path.pop()
        seen[k] = first
        path.pop()

    trees = [c["tree"] for c in plan["components"]] if mode == "protected" else old["adaptive"]

    def discover(i, j):
        if not j:
            if i + 1 < len(trees):
                discover(i + 1, len(trees[i + 1]) - 1)
            elif mode == "protected":
                confirm([k for k in seen if signs(events, seen, k)[0]])
            else:
                done()
            return
        k, left, right = trees[i][j]
        for v in [False, True]:
            # On a conflict the third answer decides this bit.
            patterns = [(v,)] if mode != "double" else [(v, v), (v, not v, v), (not v, v, v)]
            for seq in patterns:
                seen[k] = v
                path.extend([[k, b] for b in seq])
                discover(i, right if v else left)
                del path[-len(seq) :]
                del seen[k]

    discover(0, len(trees[0]) - 1 if trees else 0)
    return logs


def evaluate(plan, old, ballots, run):
    ids = sorted(k for c in plan["components"] for k in c["ids"])
    ref = {k: ballots[int(k)] <= 50 for k in ids}
    target = signs(plan["events"], ref)[1]
    table = {q: {k: weights(q, ballots[int(k)]) for k in ids} for q in SIZES}
    denominator = prod(comb(100, ballots[int(k)]) for k in ids)
    out = {}
    for mode in MODES:
        paths = leaves(plan, old, mode, run)
        out[mode] = {}
        for q in SIZES:
            total = extra = wrong = cost = 0
            for steps, value, raw in paths:
                w = prod(table[q][k][raw.get(k, (0, 0))] for k in ids)
                faults = sum((c - d if ref[k] else d) for k, (c, d) in raw.items())
                total += w
                if faults > 1:
                    extra += w
                if value != target:
                    need(mode == "plain" or faults > 1)
                    wrong += w
                cost += steps * w
            need(total == denominator)
            out[mode][str(q)] = [str(x) for x in (cost, extra, wrong)]
            if mode != "protected":
                # Independent baseline check. The effective labels for a
                # majority of three disjoint groups are independent across items.
                odds = {}
                for k in ids:
                    w = table[q][k]
                    odds[k] = (
                        [w[1, 0], w[1, 1]]
                        if mode == "plain"
                        else [w[3, 0] + 3 * w[3, 1], w[3, 3] + 3 * w[3, 2]]
                    )
                direct = 0
                for mask in range(1 << len(ids)):
                    chosen = {k: bool(mask & (1 << i)) for i, k in enumerate(ids)}
                    if signs(plan["events"], chosen)[1] != target:
                        direct += prod(odds[k][chosen[k]] for k in ids)
                need(direct == wrong)
    return dict(denominator=str(denominator), data=out, active=bool(ids))


def experiment(run):
    p = read(HERE, "policies", "6e83afc2c6a9061f31bc8e296ba9ed854097584d2d0dccf885249e8c6a68307c")[
        "groups"
    ]
    counts = read(
        HERE, "counts", "d5507304d9e18b6843d5d6fbec18e1462e4211fe37e1bcec3057ce459dc646e2"
    )
    old = read(OLD, "forecast", "f70ddef0515a3d0467d9c9361b05a14c7c200bec58021968feddf1b3a28f5644")
    blocks = {
        tag: [
            evaluate(plan, base, votes, run)
            for plan, base, votes in zip(rows, old[tag], counts[tag], strict=True)
        ]
        for tag, rows in p.items()
    }
    summary = {}
    for suffix in ("test", "dev"):
        group = [r for k, rows in blocks.items() if k.endswith("_" + suffix) for r in rows]
        summary[suffix] = {}
        for q in SIZES:
            means = {}
            for mode in MODES:
                sums = [
                    sum(
                        Fraction(int(r["data"][mode][str(q)][i]), int(r["denominator"]))
                        for r in group
                    )
                    for i in range(3)
                ]
                means[mode] = {}
                for name, n in [("all", len(group)), ("active", sum(r["active"] for r in group))]:
                    means[mode][name] = [f"{float(v / n):.9f}" for v in sums]
                print(suffix, q, mode, *means[mode]["all"], flush=True)
            summary[suffix][str(q)] = means
    return dict(blocks=blocks, summary=summary)


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--record", action="store_true")
    ap.add_argument("--production", action="store_true")
    args = ap.parse_args()
    runner = None
    if args.production:
        from reprocheck.one_error import progress

        runner = progress
    raw = (json.dumps(experiment(runner), sort_keys=True, separators=(",", ":")) + "\n").encode()
    path = HERE / "votes.json"
    if args.record:
        with path.open("xb") as f:
            f.write(raw)
    need(raw == path.read_bytes())
    print("PASS conditional votes", sha256(raw).hexdigest())
