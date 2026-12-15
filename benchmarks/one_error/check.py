"""Labeled truth tables and a fault at each possible transcript position. No planner imports."""

import argparse
from hashlib import sha256
from itertools import combinations
import json
from pathlib import Path

HERE = Path(__file__).resolve().parent
OLD = HERE / "previous" if (HERE / "previous").exists() else HERE.parent / "adaptive_review"
PIN = "6e83afc2c6a9061f31bc8e296ba9ed854097584d2d0dccf885249e8c6a68307c"


def check(v, why="invalid result"):
    if not v:
        raise ValueError(why)


def read(folder, name, pin=None):
    raw = (folder / (name + ".json")).read_bytes()
    if pin:
        check(sha256(raw).hexdigest() == pin, name)
    return json.loads(raw)


def sign(x):
    return (x > 0) - (x < 0)


def binary(n):
    steps = {1 << i: 3**i for i in range(n)}
    ix = [sum(d for bit, d in steps.items() if bit & m) for m in range(1 << n)]
    return steps, ix


def labeled(ids, truth):
    # Each ternary cell has a color (the entire target vector) or is mixed.
    n = len(ids)
    steps, ix = binary(n)
    full = (1 << n) - 1
    colors = [None] * 3**n
    for m in range(full, -1, -1):
        unseen = full ^ m
        s = m
        d = steps.get(unseen & -unseen)
        while True:
            k = ix[m] + ix[s]
            if not unseen:
                colors[k] = truth[s]
            elif colors[k + d] == colors[k + d + d]:
                colors[k] = colors[k + d]
            if not s:
                break
            s = (s - 1) & m
    single = [0] * len(colors)
    base = single.copy()
    padded = single.copy()
    robust = single.copy()
    for m in range(full, -1, -1):
        u = full ^ m
        mass = 1 << u.bit_count()
        moves = [steps[bit] for bit in steps if bit & u]
        s = m
        while True:
            k = ix[m] + ix[s]
            certain = colors[k] is not None
            if certain:
                for bit, d in steps.items():
                    if bit & m and colors[k - d * (1 + int(bool(s & bit)))] is None:
                        single[k] |= bit
            best = mass * single[k].bit_count() if certain else (2 * n + 1) * mass
            b, w = (0, best) if certain else (best, best)
            for d in moves:
                x, y = k + d, k + d + d
                best = min(best, mass + robust[x] + robust[y])
                if not certain:
                    b, w = min((b, w), (mass + base[x] + base[y], mass + padded[x] + padded[y]))
            robust[k], base[k], padded[k] = best, b, w
            if not s:
                break
            s = (s - 1) & m
    return (
        dict(protected=robust[0], plain=base[0], selective=padded[0], denominator=full + 1),
        colors,
        single,
        ix,
    )


def audit(c, old, events, run=None):
    ids = c["ids"]
    n = len(ids)
    check(len(set(ids)) == n <= 12 and n > 0)
    bit = {x: 1 << i for i, x in enumerate(ids)}
    truth = [
        tuple(sign(e["gap"] + sum(d for k, d in e["shifts"].items() if v & bit[k])) for e in events)
        for v in range(1 << n)
    ]
    opt, color, critical, ix = labeled(ids, truth)
    check(all(c[k] == v for k, v in opt.items()), "independent optimum")

    def inspect(v, fail=-1, prior=False):
        t = old if prior else c["tree"]
        pos = len(t) - 1
        m = s = 0
        path = []
        phases = []

        def take(x, stage):
            ans = bool(v & bit[x]) ^ (len(path) == fail)
            path.append([x, ans])
            phases.append(stage)
            return ans

        while pos:
            idx, u, w = t[pos]
            check(0 <= u < pos and 0 <= w < pos and not (bit[idx] & m))
            m |= bit[idx]
            ans = take(idx, "ask")
            if ans:
                s |= bit[idx]
            pos = w if ans else u
        key = ix[m] + ix[s]
        check(color[key] is not None, "unresolved discovery")
        questions = len(path)
        if prior:
            return questions, questions + critical[key].bit_count()
        conflict = False
        for idx, first in list(path):
            if not (bit[idx] & critical[key]):
                continue
            if take(idx, "confirm") == first:
                continue
            conflict = True
            if take(idx, "decide") != first:
                s ^= bit[idx]
            # Repair using the first remaining ID in the union of mixed signs.
            while color[ix[m] + ix[s]] is None:
                candidates = set()
                for j, e in enumerate(events):
                    possible = {truth[x][j] for x in range(1 << n) if (x & m) == s}
                    if len(possible) > 1:
                        candidates.update(x for x in e["shifts"] if not bit[x] & m)
                other = min(candidates)
                m |= bit[other]
                if take(other, "repair"):
                    s |= bit[other]
            break
        check(color[ix[m] + ix[s]] == truth[v], "incorrect ranking")
        check(len(path) <= 2 * n + 1)
        if run is not None:
            result = run(dict(events=events, components=[c], fixed=n), path)
            check(
                result["phase"] == "done"
                and set(result["values"]) == {x for x in ids if m & bit[x]},
                "production replay",
            )
            check(
                all(bool(s & bit[x]) == z for x, z in result["values"].items()), "production values"
            )
        return questions, len(path), conflict, phases

    count = legacy = plain = missed = found = clean = front = mixed = 0
    worst = -1
    for v in range(1 << n):
        d, r, cr, stages = inspect(v)
        check(not cr)
        clean = max(clean, r)
        front = max(front, d)
        count += r
        base, pad = inspect(v, prior=True)
        legacy += pad
        plain += base
        for j in range(r):
            d2, r2, conflict, _ = inspect(v, j)
            if conflict:
                found += 1
                worst = max(worst, r2)
            else:
                check(stages[j] == "ask" and r2 <= 2 * n)
                missed += 1
                mixed = max(mixed, r2)
    check(plain == opt["plain"] and count == opt["protected"] == missed + found)
    check(opt["selective"] <= legacy <= 2 * plain)
    return dict(
        n=n,
        max_clean=clean,
        max_fresh=front,
        max_conflict=worst,
        max_silent=mixed,
        conflicts=found,
        silent=missed,
        legacy=legacy,
        **opt,
    )


def outcome(plan, prior, run=None):
    events = plan["events"]
    blocks = []
    seen = set()
    for c, old in zip(plan["components"], prior, strict=True):
        ids = set(c["ids"])
        check(seen.isdisjoint(ids))
        seen.update(ids)
        selected = [e for e in events if ids.intersection(e["shifts"])]
        check(all(set(e["shifts"]) <= ids for e in selected))
        blocks.append(audit(c, old, selected, run))
    check(seen == {x for e in events for x in e["shifts"]} and len(seen) == plan["fixed"])
    cost = {}
    for key in ("plain", "protected", "selective", "legacy", "conflicts", "silent"):
        cost[key] = sum(b[key] << (len(seen) - b["n"]) for b in blocks)
    check(all(plan[k] == cost[k] for k in ("plain", "protected", "selective")))
    check(plan["denominator"] == 1 << len(seen))
    # After a conflict, later components no longer need confirmation.
    head = sum(b["max_clean"] for b in blocks)
    fault = 0
    for i, b in enumerate(blocks):
        before = sum(t["max_clean"] for t in blocks[:i])
        later = blocks[i + 1 :]
        fault = max(fault, before + b["max_conflict"] + sum(t["max_fresh"] for t in later))
        if b["silent"]:
            fault = max(fault, before + b["max_silent"] + sum(t["max_clean"] for t in later))
    check(fault <= 2 * len(seen) + 1)
    return dict(max_clean=head, max_fault=fault, denominator=1 << len(seen), **cost)


def transfer(block, flags, plan, old, run):
    # All full assignments, including globally irrelevant variables. Direct
    # recount and verify the entire reduction to sensitive comparisons.
    n = len(block)
    pairs = list(combinations(range(len(block[0])), 2))
    rows = []
    for v in range(1 << n):
        scores = [
            sum(x == "A" and not v & (1 << i) for i, x in enumerate(col))
            for col in zip(*block, strict=True)
        ]
        rows.append([sign(scores[x] - scores[y]) for x, y in pairs])
    events = plan["events"]
    variability = [j for j in range(len(pairs)) if len({z[j] for z in rows}) > 1]
    check([pairs[i] for i in variability] == [tuple(e["pair"]) for e in events])
    for j, e in zip(variability, events, strict=True):
        check(
            all(
                z[j] == sign(e["gap"] + sum(d for x, d in e["shifts"].items() if m & (1 << int(x))))
                for m, z in enumerate(rows)
            )
        )
    result = outcome(plan, old["adaptive"], run)
    check(result["plain"] == int(old["expected"]))
    ds = []
    for c in plan["components"]:
        t = c["tree"]
        pos = len(t) - 1
        while pos:
            k, x, y = t[pos]
            ds.append(int(k))
            pos = y if flags[int(k)] else x
    mask = sum(1 << i for i in ds)
    s = sum(z << i for i, z in enumerate(flags))
    bad = [i ^ s for i, row in enumerate(rows) if row != rows[s]]
    check(all(mask & d for d in bad))
    verify = sum(any(d & mask == (1 << i) for d in bad) for i in ds)
    result.update(asked=len(ds), paid=len(ds) + verify)
    return result


def study(run=None):
    data = read(HERE, "policies", PIN)
    pins = read(HERE, "protocol")["pins"]
    prev = {k: read(OLD, k, pins[k]) for k in ("plans", "forecast", "batches", "observed")}
    panels = {}
    for name, p in data["panels"].items():
        old = prev["plans"][name]["50"]
        check(p["events"] == old["events"] and p["panel_sha256"] == old["panel_sha256"])
        r = outcome(p, [c["trees"]["adaptive"] for c in old["components"]], run)
        panels[name] = r
        print(name, r, flush=True)
    groups = {}
    check(set(data["groups"]) == set(prev["batches"]))
    for tag, group in data["groups"].items():
        groups[tag] = [
            transfer(block, flags, p, o, run)
            for block, flags, p, o in zip(
                prev["batches"][tag],
                prev["observed"]["flags"][tag],
                group,
                prev["forecast"][tag],
                strict=True,
            )
        ]
    total = {}
    for suffix in ("test", "dev"):
        rows = [r for k, v in groups.items() if k.endswith("_" + suffix) for r in v]
        summary = {
            k: sum(row[k] * (512 // row["denominator"]) for row in rows)
            for k in ("protected", "selective", "plain", "legacy")
        }
        summary.update(
            denominator=512,
            blocks=len(rows),
            active=sum(r["paid"] > 0 for r in rows),
            observed=sum(r["paid"] for r in rows),
            fresh=sum(r["asked"] for r in rows),
            injections=sum(r["protected"] for r in rows),
            conflicts=sum(r["conflicts"] for r in rows),
        )
        total[suffix] = summary
        print(suffix, summary, flush=True)
    return dict(panels=panels, groups=groups, totals=total)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--record", action="store_true")
    parser.add_argument("--production", action="store_true")
    opts = parser.parse_args()
    runner = None
    if opts.production:
        from reprocheck.one_error import progress

        runner = progress
    raw = (json.dumps(study(runner), sort_keys=True, separators=(",", ":")) + "\n").encode()
    dest = HERE / "results.json"
    if opts.record:
        with dest.open("xb") as f:
            f.write(raw)
    check(dest.read_bytes() == raw)
    print("PASS protected paths", sha256(raw).hexdigest())
