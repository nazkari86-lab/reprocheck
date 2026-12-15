"""Reproduce five main panels using integer overlaps and a per-model bisection.

No library installation, model service or network. Run without -O.
"""

from fractions import Fraction as F
from hashlib import sha256
import json
from pathlib import Path
import sys

from verify import load, check, rank, digest, need
from oracle import minimum

MAIN = "gpt-4-1106-preview"
D = Path(__file__).resolve().parent


def interval(seq):
    d = 2 * len(seq) + 4 * (seq.count("0") + seq.count("4") + seq.count("?"))
    p = 2 * seq.count("3") + 6 * seq.count("4") + seq.count("2")
    return p, p + 6 * seq.count("?"), d


def uncertain(a, b, missing):
    bounds = {}
    values = {}
    for m, s in a.items():
        x, _, d = interval(s + b[m])
        t = missing[m]
        values[m] = F(x, d)
        bounds[m] = (F(x - t, d + 4 * t), F(x + 5 * t, d + 4 * t))
    order = rank(values, 5)
    ranges = {}
    for m, (lwr, upr) in bounds.items():
        best = 1 + sum(lo > upr for j, (lo, hi) in bounds.items() if m != j)
        worst = 1 + sum(hi > lwr for j, (lo, hi) in bounds.items() if m != j)
        if best <= 5:
            ranges[m] = [best, worst, str(lwr), str(upr)]
    witness = None
    for m in sorted(a):
        if missing[m]:
            x, _, d = interval(a[m] + b[m])
            for v, extra in [(-1, 4), (5, 4), (-1, 0), (1, 0)]:
                changed = rank({**values, m: F(x + v, d + extra)}, 5)
                if changed != order:
                    witness = dict(
                        model=m,
                        code={(-1, 4): 0, (5, 4): 4, (-1, 0): 1, (1, 0): 3}[v, extra],
                        order=changed,
                    )
                    break
        if witness:
            break
    return dict(
        ranges=ranges,
        example=witness,
        membership_fixed=all(z[1] <= 5 for z in ranges.values()),
        order_fixed=all(z[0] == z[1] for z in ranges.values()),
    )


def replay(panel, second, policy):
    first, u = panel["first"], panel["uids"]
    n = len(u)
    empty = "?" * n
    initial = {m: F(interval(s)[0], interval(s)[2]) for m, s in first.items()}
    bounds = {m: interval(s + empty) for m, s in first.items()}
    hashes = [sha256(x.encode()).digest() for x in u]
    peers = [sum(map(int, t)) for t in zip(*first.values(), strict=True)]
    path = []
    mask = {}
    for pos, m in enumerate(sorted(first, key=lambda m: (-initial[m], m))):

        def key(i, model=m, p=pos):
            v = int(first[model][i])
            return (
                0 if policy == "neutral" else -v if policy == "sided" and p < 5 else v,
                peers[i] if policy == "peers" else 0,
                hashes[i],
            )

        seq = sorted(range(n), key=key)

        def snapshot(count, model=m, order=seq):
            row = list(empty)
            for idx in order[:count]:
                row[idx] = second[model][idx]
            s = "".join(row)
            return interval(first[model] + s), s

        # Candidate must be a strict outsider, or no other interval can touch it.
        left, right = -1, n
        while right - left > 1:
            j = (left + right) // 2
            (lo, hi, d), _ = snapshot(j)
            above = below = 0
            for other, (x, y, q) in bounds.items():
                if other != m:
                    above += x * d > hi * q
                    below += y * d < lo * q
            if above >= 5 or above + below == len(first) - 1:
                right = j
            else:
                left = j
        bounds[m], mask[m] = snapshot(right)
        path.extend((m, i) for i in seq[:right])
    return path, mask


def run(folder):
    if not __debug__:
        raise ValueError("disable Python optimization to run the checks")
    data = load(folder / "data.json")
    results = load(folder / "results.json")
    assert set(results["judges"]) == set(data["judges"])
    details = {}
    for judge, v in data["judges"].items():
        reference = results["judges"][judge]["main"]
        stats = reference["costs"]
        a, b = [{m: v[k][m] for m in v["full"]} for k in ("first", "second")]
        panel = dict(first=a, uids=data["uids"], top=5, weight=3)
        h = digest(panel)
        assert h == reference["panel_sha256"]
        truth = dict(panel_sha256=h, second=b)
        info = uncertain(a, b, v["missing"])
        assert info["order_fixed"] == reference["stable"]
        details[judge] = info
        for policy in ["neutral", "loss", "peers", "sided"]:
            path, visible = replay(panel, b, policy)
            assert len(path) == stats[policy]
            proof = dict(panel_sha256=h, visible=visible, tiers=reference["tiers"])
            assert check(panel, proof, truth)["shown"] == len(path)
            transcript = dict(
                schema="reprocheck.swap.v1",
                policy=policy,
                panel_sha256=h,
                replies=[[m, panel["uids"][i], b[m][i]] for m, i in path],
            )
            assert check(panel, transcript, truth)["tiers"] == reference["tiers"]
            transcript["replies"].pop()
            assert not check(panel, transcript, truth)["forced"]
            if policy == "sided":
                assert (
                    sha256(json.dumps(path, separators=(",", ":")).encode()).hexdigest()
                    == reference["trace_sha256"]
                )
                for label, table in [("hindsight", b), ("disclosed", visible)]:
                    count, witness = minimum(panel, table, reference["tiers"])
                    assert count == stats[label]
                    proof = dict(panel_sha256=h, visible=witness, tiers=reference["tiers"])
                    assert check(panel, proof, truth)["shown"] == count
                    if judge == MAIN:
                        assert panel == load(folder / "panel.json") and truth == load(
                            folder / "reverse.json"
                        )
                        assert proof == load(folder / (label + ".json"))
        print("PASS", judge, stats, info["membership_fixed"], info["order_fixed"])
    if (folder / "uncertainty.json").exists():
        need(details == load(folder / "uncertainty.json"), "sensitivity mismatch")
    return details


if __name__ == "__main__":
    folder = Path(sys.argv[1]) if len(sys.argv) > 1 else D
    info = run(folder)
    if len(sys.argv) > 2:
        with Path(sys.argv[2]).open("x") as f:
            json.dump(info, f, sort_keys=True)
