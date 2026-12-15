"""Try to forge a certificate and compare missing-rank bounds with full enumeration."""

from copy import deepcopy
from fractions import Fraction as F
from itertools import product
from random import Random
from study import robustness, toy, inputs
from verify import verify, need, compare, point
from reprocheck import weight as w


def adversarial():
    panel, ref = inputs(toy(), 1)
    r = w.audit(panel, reverse=ref)
    verify(panel, r, ref)

    def reject(label, p, report, reference):
        try:
            verify(p, report, reference)
        except ValueError as error:
            print("PASS rejected", label, "-", error)
            return
        raise AssertionError(label)

    reject("omit interior", panel, dict(r, events=r["events"][::3]), ref)
    reject("count", panel, dict(r, total_calls=11), ref)
    reject("stamp", dict(panel, top=2), r, ref)
    edited = deepcopy(r)
    edited["session"]["replies"][1] = edited["session"]["replies"][0]
    reject("repeat", panel, edited, ref)
    edited = deepcopy(r)
    first = edited["session"]["replies"][0]
    first[2] = str((int(first[2]) + 1) % 5)
    reject("wrong answer", panel, edited, ref)
    edited = deepcopy(r)
    edited["events"][1]["weight"] = "2333/1000"
    reject("approximate root", panel, edited, ref)
    edited = deepcopy(r)
    edited["events"][2]["at"] = [["B"]]
    reject("lost tie", panel, edited, ref)
    edited = deepcopy(r)
    edited["session"]["replies"].pop()
    edited["total_calls"] = edited["reverse_calls"] = 11
    reject("short", panel, edited, None)
    a, b = "000000000000003344", "001111111112222222"
    p, rev = inputs(
        dict(first=dict(A=a[:9], B=b[:9]), second=dict(A=a[9:], B=b[9:]), uids=list("abcdefghi")), 1
    )
    tangent = w.audit(p, reverse=rev)
    verify(p, tangent, rev)
    reject("missed tangent", p, dict(tangent, events=tangent["events"][::2]), rev)


def brute():
    rng = Random(20261215)
    total = 0
    for _ in range(120):
        raw = list(rng.choices("01234", k=12))
        missing = rng.sample(range(12), 2)
        for i in missing:
            raw[i] = "?"
        k = rng.randrange(1, 5)
        result = robustness({i: w.bounds("".join(raw[3 * i : 3 * i + 3])) for i in range(4)}, k)
        for weight in [F(1), F(3, 2), F(2), F(12, 5), F(3)]:
            x = w.rational(weight)
            for event in result["events"]:
                if "sqrt" in event["weight"]:
                    relation = compare(point(event["weight"]), point(x.text()))
                else:
                    relation = F(event["weight"]) - weight
                if relation > 0:
                    break
                if relation == 0:
                    actual = event["at"]
                    break
                actual = event["after"]
            answers = []
            for codes in product("01234", repeat=2):
                completed = raw.copy()
                for i, c in zip(missing, codes, strict=True):
                    completed[i] = c
                scores = []
                for start in range(0, 12, 3):
                    s = completed[start : start + 3]
                    den = sum(weight if c in "04" else 1 for c in s)
                    scores.append((s.count("4") * weight + s.count("3") + F(s.count("2"), 2)) / den)
                ranks = tuple(1 + sum(t > v for t in scores) for v in scores)
                answers.append(
                    (
                        tuple(a == 1 for a in ranks),
                        tuple(a <= k for a in ranks),
                        tuple(min(k + 1, a) for a in ranks),
                    )
                )
            for j, key in enumerate(("winner", "members", "order")):
                need(actual[key] == (len({v[j] for v in answers}) == 1), "uncertainty mismatch")
            total += len(answers)
    print("PASS enumerated missing verdict assignments", total)


if __name__ == "__main__":
    adversarial()
    brute()
