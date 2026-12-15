"""Audit compressed query logs without installing the library or trusting its scheduler."""

from fractions import Fraction as F
from hashlib import sha256
from math import isqrt
from pathlib import Path

from verify import (
    compare,
    evaluate,
    gap,
    need,
    point,
    read,
    samples,
    verify,
    verify_events,
    verify_panel,
)

BASE = Path(__file__).resolve().parent
SWAP = BASE.parent / "swap"
ONE, THREE = point("1"), point("3")


def zeros(p):
    a, b, c = p
    if not a:
        if b:
            yield point(str(F(-c, b)))
        return
    if a < 0:
        a, b, c = -a, -b, -c
    r = b * b - 4 * a * c
    if r < 0:
        return
    for s in (-1, 1):
        if isqrt(r) ** 2 == r:
            yield point(str(F(-b + s * isqrt(r), 2 * a)))
        else:
            yield (-b, 2 * a, r, s)


def ask(rows, m, k, t):
    lo, hi = rows[m]
    others = [v for key, v in rows.items() if key != m]
    if t:
        low, high = F(*lo[t - 1]), F(*hi[t - 1])
        rivals = [(F(*a[t - 1]), F(*b[t - 1])) for a, b in others]
        cutoff = sorted([a for a, _ in rivals] + [F(-1)], reverse=True)[k - 1]
        return high >= cutoff and any(low <= b and a <= high and b >= cutoff for a, b in rivals)
    diffs = [(gap(a, hi), gap(b, lo)) for a, b in others]

    def possible(x):
        signs = [evaluate(x, p) for p, _ in diffs]
        return sum(s > 0 for s in signs) < k and any(
            s <= 0 and evaluate(x, q) >= 0 for s, (_, q) in zip(signs, diffs, strict=True)
        )

    if possible(ONE) or possible(THREE):
        return True
    return any(
        compare(ONE, x) < 0 and compare(x, THREE) < 0 and possible(x)
        for pair in diffs
        for p in pair
        for x in zeros(p)
    )


def replay(panel, second, summary, policy, t=0, prior=None):
    uids, first = panel["uids"], panel["first"]
    n = len(uids)
    sequence = sorted(range(n), key=lambda i: sha256(uids[i].encode()).digest())
    mask = {m: list(prior[m]) if prior else ["?"] * n for m in first}
    rank = sorted(first, key=lambda m: (-F(*samples(first[m], "0")[(t or 3) - 1]), m))

    def row(m):
        return tuple(samples(first[m] + "".join(mask[m]), s) for s in "04")

    rows = {m: row(m) for m in first}
    log = []
    counts = summary["prefixes"]
    need(set(counts) <= set(first), "unknown count key")
    for m in rank:
        seq = [i for i in sequence if mask[m][i] == "?"]
        if policy == "loss":
            seq.sort(key=first[m].__getitem__)
        count = counts.get(m, 0)
        need(type(count) is int and 0 <= count <= len(seq), "prefix length")
        # Relevance is monotone as the current interval shrinks.
        for j, i in enumerate(seq[:count]):
            if j == count - 1:
                rows[m] = row(m)
                need(ask(rows, m, panel["top"], t), "redundant last query")
            mask[m][i] = second[m][i]
            log.append([m, uids[i], second[m][i]])
        rows[m] = row(m)
        if count < len(seq):
            need(not ask(rows, m, panel["top"], t), "premature stop")
    need(len(log) == summary["count"], "wrong total")
    return {m: "".join(v) for m, v in mask.items()}, log


def validate(data, result, k=5):
    first, second = data["first"], data["second"]
    panel = dict(first=first, uids=data["uids"], top=k, weight=3)
    stamp = verify_panel(panel)
    ref = dict(panel_sha256=stamp, second=second)
    events = result["events"]
    n = len(data["uids"])
    need(
        len(first) * n == result["full"] and result["uids"] == n and result["models"] == len(first),
        "population",
    )
    verify_events(panel, second, events)

    def proof(policy, log, ev=events, witness=None, at=None):
        session = dict(
            schema="reprocheck.weight.v1",
            panel_sha256=stamp,
            policy=policy,
            replies=log,
            prior=None,
        )
        nxt = dict(model=at[0], uid=at[1]) if at else None
        report = dict(
            next=nxt,
            finished=witness is None,
            reverse_calls=len(log),
            total_calls=len(log),
            previous_calls=0,
            domain=[1, 3],
            events=ev,
            session=session,
            witness=witness,
        )
        verify(panel, report, ref)

    for policy in ["loss", "neutral"]:
        _, log = replay(panel, second, result[policy], policy)
        proof(policy, log)
        proof(policy, log[:-1], [], result[policy]["before"], log[-1])
    masks = []
    for t in (1, 3):
        mask, log = replay(panel, second, result["w" + str(t)], "loss", t)
        masks.append(mask)
    _, new = replay(panel, second, result["extra"], "loss", prior=masks[1])
    proof("loss", log + new)
    need(len(log) + len(new) == result["reuse_total"], "upgrade count")
    need(result["point_max"] == max(result["w1"]["count"], result["w3"]["count"]), "endpoint max")
    need(result["both_passes"] == result["full"] + result["loss"]["count"], "two-pass cost")
    union = []
    hidden = None
    for m in first:
        for i, uid in enumerate(panel["uids"]):
            if any(mask[m][i] != "?" for mask in masks):
                union.append([m, uid, second[m][i]])
            else:
                hidden = (m, uid)
    u = result["union"]
    need(len(union) == u["count"], "union count")
    if u["finished"]:
        proof("loss", union)
    else:
        proof("loss", union, [], u["witness"], hidden)
    ties = {m for e in events for g in (e["at"] + (e["after"] or [])) if len(g) > 1 for m in g}
    need(
        result["mandatory"] == n * len(ties) and sorted(ties) == result["forced"], "mandatory rows"
    )
    if "published_replay" in result:
        old = read(SWAP / "session.json")
        need(
            result["published_replay"]
            == dict(policy=old["policy"], original=len(old["replies"]), extra=0),
            "old log",
        )
        proof("loss", old["replies"])
    return stamp


def main():
    data = read(BASE / "v2.json")
    old = read(SWAP / "data.json")
    data.update({"v0.1/" + tag: dict(v, uids=old["uids"]) for tag, v in old["judges"].items()})
    results = read(BASE / "results.json")
    need(set(data) == set(results["panels"]), "missing panels")
    for tag, d in data.items():
        stamp = validate(d, results["panels"][tag])
        print("PASS", tag, stamp[:10], flush=True)
    toy = read(BASE / "toy.json")
    validate(toy["data"], toy["result"], 1)
    for name in ["report", "partial"]:
        verify(
            read(BASE / "panel.json"), read(BASE / (name + ".json")), read(BASE / "reverse.json")
        )
    for group, summary in results["summary"].items():
        chosen = [
            r
            for key, r in results["panels"].items()
            if group
            == (
                "legacy"
                if key.startswith("v0.1/")
                else "primary"
                if "/hard_prompt/" in key
                else "secondary"
            )
        ]

        def total(k):
            return sum(r[k]["count"] if type(r[k]) is dict else r[k] for r in chosen)

        for key in ("full", "both_passes", "point_max", "neutral", "union", "extra", "mandatory"):
            need(total(key) == summary[key], "bad aggregate " + key)
        calls = total("loss")
        need(len(chosen) == summary["panels"] and calls == summary["calls"], "group totals")
        need(
            summary["union_ok"] == sum(r["union"]["finished"] for r in chosen)
            and summary["w3_ok"] == sum(not r["extra"]["count"] for r in chosen),
            "group sufficiency",
        )
        if chosen:
            need(
                summary["saved_20"] == (calls * 100 <= 80 * total("full"))
                and summary["overhead_10"] == (calls * 100 <= 110 * total("point_max")),
                "criteria",
            )
    print(
        "PASS",
        len(data),
        "archive panels + constructed case, schedules, interval proofs and cost totals",
    )


if __name__ == "__main__":
    main()
