"""Offline minimum disclosure, preserving exact weighted order including ties.
Independent of the production scheduler. Also accepts already sparse certificates.
"""

from bisect import bisect_left
from fractions import Fraction as F
from itertools import groupby
from collections import Counter


class Profile:
    def __init__(self, first, second, w):
        self.digits = second
        self.w = w
        self.rem = second.count("?")
        self.n = len(second) - self.rem
        self.a = 2 * w
        counts = Counter(first + second)
        self.p = self.a * counts["4"] + counts["2"] + 2 * counts["3"]
        self.d = 2 * (len(first) + len(second)) + (self.a - 2) * (
            counts["4"] + counts["0"] + self.rem
        )
        self.low = F(self.p, self.d)
        self.high = F(self.p + self.a * self.rem, self.d)
        self.freq = [second.count(str(i)) for i in range(5)]

    def options(self, ceiling, floor):
        """For each count h hidden, largest lower bound with upper < ceiling."""
        j, k, ties_available, m, n = self.freq
        a = self.a
        for h in range(self.n + 1):
            best = None
            for q in range(max(0, h - j - n), min(h, k + ties_available + m) + 1):
                # q ordinary and h-q decisive hidden votes. Need to hide enough points.
                s = h - q
                d = self.d + (a - 2) * q
                target = (
                    self.p + a * (h + self.rem) - (d * ceiling.numerator - 1) // ceiling.denominator
                )
                least = max(0, q - k) + max(0, q - k - ties_available)
                most = min(q, m) + min(q, m + ties_available)
                z = max(0, s - j, (target - most + a - 1) // a)
                if z > min(n, s):
                    continue
                value = max(least, target - a * z)
                if not ties_available and value % 2:
                    value += 1
                if value > most:
                    continue
                wins = max(0, (value - ties_available + 1) // 2, value - q)
                ties = value - 2 * wins
                hidden = (s - z, q - wins - ties, ties, wins, z)
                assert all(0 <= x <= c for x, c in zip(hidden, self.freq, strict=True))
                lower = F(self.p - a * z - value, d)
                if lower > floor and (best is None or lower > best[0]):
                    best = lower, hidden
            if best is None:
                break
            yield h, best[0], best[1]

    def outside(self):
        # Hide strong wins, then weak wins, draws, weak losses and strong losses.
        p = self.p + self.a * self.rem
        d = self.d
        curve = [F(p, d)]
        for i, n in reversed(list(enumerate(self.freq))):
            for _ in range(n):
                p += self.a - (0, 0, 1, 2, self.a)[i]
                d += 0 if i in (0, 4) else self.a - 2
                curve.append(F(p, d))
        return curve

    def hide(self, counts):
        counts = list(counts)
        out = []
        for c in self.digits:
            if c != "?" and counts[int(c)]:
                counts[int(c)] -= 1
                c = "?"
            out.append(c)
        assert not any(counts)
        return "".join(out)


def minimum(panel, second, tiers):
    w = panel["weight"]
    profiles = {m: Profile(first, second[m], w) for m, first in panel["first"].items()}
    names = [x for t in tiers for x in t]
    outside = sorted(set(profiles) - set(names))
    # count hidden -> (largest lower score at current boundary, hidden witness)
    states = {0: (F(2), {})}
    for pos, tier in enumerate(tiers):
        row = profiles[tier[0]]
        below = tiers[pos + 1] if pos + 1 < len(tiers) else outside
        floor = max((profiles[m].high for m in below), default=F(-1))
        assert row.low > floor
        if len(tier) > 1:
            assert all(profiles[m].low == profiles[m].high == row.low for m in tier)
            count = max(states)
            states = {count: (row.low, states[count][1])}
            continue
        best = {}
        for count, (cap, proof) in states.items():
            for h, lower, choice in row.options(cap, floor):
                key = count + h
                if key not in best or lower > best[key][0]:
                    best[key] = (lower, {**proof, tier[0]: choice})
        states = {}
        high = F(-1)
        for key in sorted(best, reverse=True):
            if best[key][0] > high:
                states[key] = best[key]
                high = best[key][0]
    curves = {m: profiles[m].outside() for m in outside}

    def openings(count):
        cap = states[count][0]
        return {m: bisect_left(v, cap) - 1 for m, v in curves.items()}

    gain, key = max((c + sum(openings(c).values()), c) for c in states)
    hidden = dict(states[key][1])
    for m, h in openings(key).items():
        assert h >= 0
        v = profiles[m].freq
        hidden[m] = [min(v[i], max(0, h - sum(v[i + 1 :]))) for i in range(5)]
    mask = {m: pr.hide(hidden.get(m, (0,) * 5)) for m, pr in profiles.items()}
    return sum(x.n for x in profiles.values()) - gain, mask


def direct(panel, second):
    """Slow independent exact weak order using endpoints. Return None on ambiguity."""
    scores = {}
    for m, s in panel["first"].items():

        def value(missing):
            seq = (s + second[m]).replace("?", missing)
            total = sum(panel["weight"] if c in "04" else 1 for c in seq)
            return F(
                2 * panel["weight"] * seq.count("4") + 2 * seq.count("3") + seq.count("2"),
                2 * total,
            )

        scores[m] = (value("0"), value("4"))
    groups = []
    names = sorted(scores, key=lambda m: (-scores[m][0], m))
    for score, items in groupby(names, key=lambda m: scores[m][0]):
        group = list(items)
        if len(group) > 1 and any(scores[m][1] != score for m in group):
            return None
        groups.append(group)
        names = names[len(group) :]
        if any(scores[m][1] >= score for m in names):
            return None
        if len(scores) - len(names) >= panel["top"]:
            return groups
    raise ValueError("no prefix")
