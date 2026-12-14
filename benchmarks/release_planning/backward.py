"""Separate forward/backward check, with no planner imports or secret labels."""

from collections import Counter
from fractions import Fraction
from hashlib import sha256
from itertools import groupby
import json
from pathlib import Path

HERE = Path(__file__).resolve().parent


def check(condition):
    if not condition:
        raise ValueError("public check failed")


def key(v):
    return (json.dumps(v, sort_keys=True, separators=(",", ":")) + "\n").encode()


def ranks(values):
    # Equality at the last included position remains visible.
    result = [0] * len(values)
    seen = 0
    for _, ids in groupby(
        sorted(range(len(values)), key=values.__getitem__, reverse=True), values.__getitem__
    ):
        group = list(ids)
        for i in group:
            result[i] = seen
        seen += len(group)
    return result


def targets(table, forecast, actual):
    pairs = []
    for a, b in actual["cuts"].values():
        if (a, b) not in pairs:
            pairs.append((a, b))
    return [(a, b, actual["ranking"]) for a, b in pairs] + [
        (*forecast["options"][-1]["cuts"], forecast["options"][-1]["witness"])
    ]


def calc(table, forecast, actual):
    rows = table["rows"]
    n = len(rows)
    m = len(table["models"])
    needed = targets(table, forecast, actual)
    check(len(needed) <= 8)
    # Deliberately different origin, radix and branching from the product
    # division code. Keep one forward layer per informative item.
    base = 2 * n + 1
    places = [base**j for j in range(m - 1)]
    start = n * sum(places)
    terms = []
    for i, (_, old, v) in enumerate(rows):
        check(old == 2)

        def impact(x):
            return sum(j * ((u == x) - (v[-1] == x)) for j, u in zip(places, v[:-1], strict=True))

        lo, hi = impact(0), impact(1)
        start += lo
        if hi != lo:
            terms.append((i, hi - lo, 1 + v.count(0), 1 + v.count(1)))
    frequency = Counter(abs(t[1]) for t in terms)
    terms.sort(key=lambda t: (-frequency[abs(t[1])], abs(t[1])))
    prev = [{start: 1}]
    work = 1
    for _, step, a, b in terms:
        out = {}
        for state, weight in prev[-1].items():
            out[state] = out.get(state, 0) + a * weight
            out[state + step] = out.get(state + step, 0) + b * weight
        prev.append(out)
        work += len(out)
        check(work <= 12000000)
    totals = prev.pop()
    check(len(totals) == forecast["states"])
    # One exact packed integer per state for all requested published prefixes.
    normalizer = sum(totals.values())
    bits = normalizer.bit_length()
    mask = (1 << bits) - 1
    succ = {}
    classes = {}
    for state in totals:
        relative = [state // j % base - n for j in places] + [0]
        ra, rb = [
            tuple(ranks([u + v for u, v in zip(fixed, relative, strict=True)]))
            for fixed in table["fixed"]
        ]
        if (ra, rb) not in classes:
            code = 0
            for j, (a, b, (want_a, want_b)) in enumerate(needed):
                if all(min(c, a) == min(t, a) for c, t in zip(ra, want_a, strict=True)) and all(
                    min(c, b) == min(t, b) for c, t in zip(rb, want_b, strict=True)
                ):
                    code += 1 << (bits * j)
            classes[ra, rb] = code
        succ[state] = classes[ra, rb]
    check(len(classes) == forecast["options"][-1]["outcomes"])
    del totals
    answers = {}
    for i, step, a, b in reversed(terms):
        saved = {}
        total = 0
        for state, mass in prev.pop().items():
            right = b * succ[state + step]
            total += mass * right
            saved[state] = a * succ[state] + right
        answers[i] = total
        succ = saved
    cert = None
    for j, (a, b, rank_pair) in enumerate(needed):

        def unpack(value):
            return (value >> (bits * j)) & mask

        t = unpack(succ[start])
        check(t > 0)
        post = [
            Fraction(unpack(answers[i]), t)
            if i in answers
            else Fraction(1 + v.count(1), 2 + v.count(0) + v.count(1))
            for i, (_, _, v) in enumerate(rows)
        ]
        if j == len(needed) - 1:
            forced = sum(z in (0, 1) for z in post)
            check(forced == forecast["options"][-1]["max_forced"])
            cert = dict(
                worst=rank_pair, forced=forced, votes_exact_event_mass=str(Fraction(t, normalizer))
            )
        else:
            digest = sha256(key({"p": [str(z) for z in post]})).hexdigest()
            for label, depth in actual["cuts"].items():
                if depth == [a, b]:
                    check(actual["results"]["votes"][label]["probabilities_sha256"] == digest)
    return cert


def tie_ranges(results):
    # A common answer for old and new ties on each item. Different items
    # can independently use either tie convention. Ex post sharp range.
    out = {}
    for tag, r in results.items():
        c = r["changes"]
        stable = c["wrong_to_right"] - c["right_to_wrong"]
        lo = stable - c["tie_to_wrong"] - c["right_to_tie"]
        hi = stable + c["tie_to_right"] + c["wrong_to_tie"]
        check((lo + hi) / 2 == r["delta"])
        out[tag] = [lo, hi]
    return out


if __name__ == "__main__":
    import argparse

    parser = argparse.ArgumentParser()
    parser.add_argument("--create", action="store_true")
    args = parser.parse_args()
    tables = json.loads((HERE / "tables.json").read_bytes())
    forecasts = json.loads((HERE / "predictions.json").read_bytes())
    scored = json.loads((HERE / "observed.json").read_bytes())["splits"]
    output = {}
    for name, t in tables.items():
        cert = calc(t, forecasts[name]["forecast"], scored[name])
        cert["tie_ranges"] = tie_ranges(scored[name]["results"]["votes"])
        print(
            name,
            cert["forced"],
            float(Fraction(cert["votes_exact_event_mass"])),
            cert["tie_ranges"]["full"],
            flush=True,
        )
        output[name] = cert
    data = key(output)
    path = HERE / "sensitivity.json"
    if args.create:
        with path.open("xb") as f:
            f.write(data)
    check(data == path.read_bytes())
    print("PASS all 24 vote posterior vectors, 4 full-order witnesses and tie ranges")
