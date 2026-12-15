"""Count reads to resolve fixed 100-ballot majorities. No network, no simulation of votes."""

import argparse
from fractions import Fraction
from functools import cache
from hashlib import sha256
from itertools import combinations
import json
from math import comb
from pathlib import Path

DIR = Path(__file__).resolve().parent
OLD = DIR / "previous" if (DIR / "previous").exists() else DIR.parent / "adaptive_review"
KEYS = ("ordinary", "twice", "all", "critical", "legacy")


def check(b):
    if not b:
        raise ValueError("invalid majority audit")


def read(folder, key, pin):
    raw = (folder / (key + ".json")).read_bytes()
    check(sha256(raw).hexdigest() == pin)
    return json.loads(raw)


@cache
def means(support):
    total, t = (support, 51) if support > 50 else (100 - support, 50)
    ordinary = Fraction(t * 101, total + 1)
    hard = Fraction((t + 1) * 101, total + 1) if total > t else Fraction(100 + t)
    # Independently sum the full distribution of positions of the kth success.
    for rank, x in [(t, ordinary), (t + 1, hard)]:
        if rank > total:
            check(x == 100 + total)
            continue
        ways = [
            (j, comb(j - 1, rank - 1) * comb(100 - j, total - rank))
            for j in range(rank, 101 - total + rank)
        ]
        check(sum(w for j, w in ways) == comb(100, total))
        check(sum(j * w for j, w in ways) == x * comb(100, total))
    return ordinary, hard


def direct(codes, drops):
    scores = [
        sum(x == "A" and not (drops >> i) & 1 for i, x in enumerate(col))
        for col in zip(*codes, strict=True)
    ]
    return tuple((x > y) - (x < y) for x, y in combinations(scores, 2))


def evaluate(codes, support, plan, old):
    n = len(codes)
    bits = sum((x <= 50) << i for i, x in enumerate(support))
    truth = direct(codes, bits)
    differences = [i ^ bits for i in range(1 << n) if direct(codes, i) != truth]

    def cost(trees):
        seen = []
        for tree in trees:
            node = len(tree) - 1
            while node:
                k, left, right = tree[node]
                i = int(k)
                check(i not in seen)
                seen.append(i)
                node = right if bits & (1 << i) else left
        mask = sum(1 << i for i in seen)
        check(all(mask & d for d in differences))
        crit = [i for i in seen if any(mask & d == (1 << i) for d in differences)]
        normal = hard = partial = Fraction(0)
        for i in seen:
            x, y = means(support[i])
            normal += x
            hard += y
            partial += y if i in crit else x
        return seen, crit, normal, hard, partial

    seen, crit, x, y, z = cost([c["tree"] for c in plan["components"]])
    prev = cost(old["adaptive"])[-1]
    return dict(ids=seen, critical=crit, cost=list(map(str, [x, 2 * x, y, z, prev])))


def order(tag, j, counts):
    result = {}
    for i, n in enumerate(counts):
        indices = sorted(
            range(1, 101), key=lambda slot: sha256(f"rc57/{tag}/{j}/{i}/{slot}".encode()).digest()
        )
        result[str(i)] = set(indices[:n])
    return result


def inject(tag, j, counts, codes, plan, engine):
    votes = order(tag, j, counts)
    original = sum((v <= 50) << i for i, v in enumerate(counts))
    wanted = direct(codes, original)

    def run(fault):
        it = engine(plan, 100)
        length = 0
        try:
            k, slot, _ = next(it)
            while True:
                b = (slot in votes[k]) ^ (length == fault)
                length += 1
                k, slot, _ = it.send(b)
        except StopIteration as done:
            result = done.value
        v = result["values"]
        # Compare a canonical completion to direct scores. Test every remaining
        # completion through independently recomputed pairwise min/max margins.
        mask = sum(y << int(k) for k, y in v.items())
        check(direct(codes, mask) == wanted)
        for a, b in combinations(range(len(codes[0])), 2):
            lo = hi = 0
            for i, code in enumerate(codes):
                diff = (code[a] == "A") - (code[b] == "A")
                if str(i) in v:
                    lo += diff * (not v[str(i)])
                    hi += diff * (not v[str(i)])
                else:
                    lo += min(0, diff)
                    hi += max(0, diff)
            check((lo > 0) - (lo < 0) == (hi > 0) - (hi < 0))
        check(length <= 200 * plan["fixed"] + 1)
        return length, result["conflict"]

    clean, conflict = run(-1)
    check(conflict is None)
    found = 0
    maximum = 0
    for pos in range(clean):
        size, conflict = run(pos)
        found += conflict is not None
        maximum = max(size, maximum)
    return [clean, found, maximum]


def study(engine):
    policies = read(
        DIR, "policies", "6e83afc2c6a9061f31bc8e296ba9ed854097584d2d0dccf885249e8c6a68307c"
    )["groups"]
    counts = read(DIR, "counts", "d5507304d9e18b6843d5d6fbec18e1462e4211fe37e1bcec3057ce459dc646e2")
    old = read(OLD, "forecast", "f70ddef0515a3d0467d9c9361b05a14c7c200bec58021968feddf1b3a28f5644")
    codes = read(OLD, "batches", "51e062fdbf15d0e5145d4b8df3403644cbaa5ac0e91b8a63920dbd075af5dc93")
    data = {}
    stress = {}
    for tag, group in policies.items():
        data[tag] = []
        stress[tag] = []
        for j, (plan, ref, cs, vs) in enumerate(
            zip(group, old[tag], codes[tag], counts[tag], strict=True)
        ):
            r = evaluate(cs, vs, plan, ref)
            data[tag].append(r)
            if engine:
                stress[tag].append(inject(tag, j, vs, cs, plan, engine))
    totals = {}
    for split in ("test", "dev"):
        cases = [r for tag, group in data.items() if tag.endswith("_" + split) for r in group]
        total = {key: sum(Fraction(t["cost"][i]) for t in cases) for i, key in enumerate(KEYS)}
        target = 100 * total["critical"] <= 98 * total["all"]
        print(
            split, {k: round(float(x), 4) for k, x in total.items()}, "target", target, flush=True
        )
        totals[split] = dict(cost={k: str(x) for k, x in total.items()}, target=target)
        if engine:
            faults = [r for tag, g in stress.items() if tag.endswith("_" + split) for r in g]
            print(
                split,
                "faults",
                sum(t[0] for t in faults),
                "conflicts",
                sum(t[1] for t in faults),
                "maximum",
                max(t[2] for t in faults),
            )
    return dict(totals=totals, blocks=data), stress


def save(name, obj, record):
    raw = (json.dumps(obj, sort_keys=True, separators=(",", ":")) + "\n").encode()
    path = DIR / (name + ".json")
    if record:
        with path.open("xb") as f:
            f.write(raw)
    check(raw == path.read_bytes())
    print("PASS", name, sha256(raw).hexdigest())


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--record", action="store_true")
    ap.add_argument("--production", action="store_true")
    args = ap.parse_args()
    runner = None
    if args.production:
        from reprocheck.ballot_review import dialog

        runner = dialog
    result, stress = study(runner)
    save("ballots", result, args.record)
    if runner:
        save("injections", stress, args.record)
