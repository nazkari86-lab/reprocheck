"""Directly enumerate final keys and independently optimize a full item-by-budget DP."""

from itertools import product
from random import Random
from reprocheck.translations import profiles, witness, LETTERS


def need(c):
    if not c:
        raise ValueError("oracle mismatch")


def tiny():
    final = []
    for pattern in product("ABC", repeat=4):
        changes = [pattern[i : i + 2] for i in (0, 2)]
        old = [sum(c != "A" for c in p) for p in changes]
        shared = [int(p[0] != p[1]) for p in changes]
        costs = []
        for new in [shared, [0, 0]]:
            costs.append([sum(old), min(old[0] + new[1], new[0] + old[1]), sum(new)])
        final.append((pattern, costs))
    count = 0
    for rows in product(["".join(r) for r in product("AB-", repeat=2)], repeat=4):
        items = [("x", "A", rows[:2]), ("y", "A", rows[2:])]
        w = int(sum((r[0] == "A") - (r[1] == "A") for r in rows) < 0)
        best = [[5] * 3 for _ in range(2)]
        for key, costs in final:
            if sum((s[w] == k) - (s[1 - w] == k) for s, k in zip(rows, key, strict=True)) <= 0:
                for i in range(2):
                    for j in range(3):
                        best[i][j] = min(best[i][j], costs[i][j])
        for mode, c in enumerate(profiles(items, w, 1 - w)):
            need(best[mode] == [c.local[min(j, len(c.local) - 1)] for j in range(3)])
        count += 1
    print("PASS", count, "prediction tables,", count * len(final), "final key enumerations")


def reference(items, w, v, flat):
    # Fully enumerate item options, maintaining only the smallest possible
    # margin for each exact number of allocated source and translation edits.
    dp = {(0, 0): 0}
    for _, old, cols in items:
        options = {}
        for key in LETTERS:
            score = [int(s[w] == key) - int(s[v] == key) for s in cols]
            worst = [min(int(s[w] == x) - int(s[v] == x) for x in LETTERS) for s in cols]
            gains = sorted((x - y for x, y in zip(score, worst, strict=True)), reverse=True)
            for j in range(len(gains) + 1):
                q = (int(key != old), j)
                val = sum(worst) if key != old and flat else sum(score) - sum(gains[:j])
                options[q] = min(val, options.get(q, val))
        nxt = {}
        for (i, j), a in dp.items():
            for (s, t), b in options.items():
                pos = (i + s, j + t)
                nxt[pos] = min(a + b, nxt.get(pos, a + b))
        dp = nxt
    return [min(j for (i, j), m in dp.items() if m <= 0 and i <= q) for q in range(len(items) + 1)]


def randomized():
    rng = Random(540101)
    fallback = shortcut = 0
    for _ in range(600):
        n, r = rng.randint(2, 6), rng.randint(2, 6)
        items = [
            (
                str(i),
                "A",
                [rng.choice("A- A- A- A- B- AB AB AC AA BA -- BC".split()) for _ in range(r)],
            )
            for i in range(n)
        ]
        w = int(sum((s[0] == key) - (s[1] == key) for _, key, rows in items for s in rows) < 0)
        for mode, c in enumerate(profiles(items, w, 1 - w)):
            truth = reference(items, w, 1 - w, mode)
            need(truth == [c.local[min(j, len(c.local) - 1)] for j in range(n + 1)])
            fallback += bool(c.extra)
            shortcut += c.local != c.shortcut
            for q, local in enumerate(c.local):
                proof = witness(items, list(LETTERS[:r]), w, 1 - w, c, q)
                need(
                    len(proof["shared"]) <= q
                    and len(proof["local"]) == local
                    and proof["margin_after"] <= 0
                )
    need(fallback > 0 and shortcut > 0)
    print(
        "PASS 1200 full item DP comparisons, fallback",
        fallback,
        "two-point shortcut misses",
        shortcut,
    )


if __name__ == "__main__":
    tiny()
    randomized()
