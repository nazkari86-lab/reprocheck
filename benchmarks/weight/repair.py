"""Retrospective minimum extra cells after pooling two endpoint certificates.

Applicable when every row ever displayed is already fully revealed.
Independent of the main package. All reverse scores are known to the oracle.
"""

from hashlib import sha256
from itertools import combinations, product
from pathlib import Path
import argparse

from check import BASE, replay
from verify import canonical, gap, need, point, positive, read, samples, verify_events


def constraints(events, fixed):
    cells = []
    for i, event in enumerate(events):
        x = point(event["weight"])
        cells.append((fixed[event["at"][-1][0]], x, None))
        if event["after"]:
            y = point(events[i + 1]["weight"])
            cells.append((fixed[event["after"][-1][0]], x, y))
    return cells


def safe(text, cells):
    upper = samples(text, "4")
    return all(positive(gap(cutoff, upper), left, right) for cutoff, left, right in cells)


def count(first, visible, truth, seq, cells):
    row = list(visible)
    for j in range(len(seq) + 1):
        if safe(first + "".join(row), cells):
            return j
        if j != len(seq):
            row[seq[j]] = truth[seq[j]]
    raise ValueError("competitor cannot be excluded")


def solve(data, result):
    ids, first, second = data["uids"], data["first"], data["second"]
    panel = dict(uids=ids, first=first, top=5, weight=3)
    start = {}
    for t in (1, 3):
        mask, _ = replay(panel, second, result["w" + str(t)], "loss", t)
        for m, s in mask.items():
            if m not in start or start[m].count("?") > s.count("?"):
                start[m] = s
    n = len(ids)
    need(
        sum(n - s.count("?") for s in start.values()) == result["union"]["count"], "endpoint union"
    )
    events = result["events"]
    prefix = {m for e in events for g in e["at"] + (e["after"] or []) for m in g}
    need(all("?" not in start[m] for m in prefix), "precondition on prefix rows")
    cells = constraints(events, {m: samples(first[m] + start[m], "4") for m in prefix})
    details = {}
    uid_order = sorted(range(n), key=lambda i: sha256(ids[i].encode()).digest())
    outputs = [start.copy(), start.copy()]
    for m in sorted(set(first) - prefix):
        row = start[m]
        if safe(first[m] + row, cells):
            continue
        hidden = [i for i in uid_order if row[i] == "?"]
        policy = sorted(hidden, key=first[m].__getitem__)
        oracle = sorted(hidden, key=second[m].__getitem__)
        counts = []
        for target, seq in zip(outputs, [policy, oracle], strict=True):
            j = count(first[m], row, second[m], seq, cells)
            counts.append(j)
            edited = list(row)
            for i in seq[:j]:
                edited[i] = second[m][i]
            target[m] = "".join(edited)
        need(0 < counts[1] <= counts[0], "oracle ordering")
        details[m] = dict(loss=counts[0], minimum=counts[1])
    for out in outputs:
        verify_events(panel, out, events)
    need(bool(details) == (not result["union"]["finished"]), "union sufficiency")
    return dict(
        rows=details,
        loss=sum(v["loss"] for v in details.values()),
        minimum=sum(v["minimum"] for v in details.values()),
    )


def exhaustive():
    checks = 0
    for s in ("331", "403", "421", "143", "343", "223"):
        cells = [(samples(s, "4"), point("1"), point("3"))]
        for t in product("01234", repeat=3):
            if not safe("".join(t), cells):
                continue
            j = count("", "???", t, sorted(range(3), key=t.__getitem__), cells)
            optimum = next(
                k
                for k in range(4)
                if any(
                    safe("".join(t[i] if i in show else "?" for i in range(3)), cells)
                    for show in combinations(range(3), k)
                )
            )
            need(j == optimum, "subset optimum")
            checks += 1
    return checks


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("--out", type=Path)
    args = p.parse_args()
    print("Exhaustive subsets", exhaustive())
    results = read(BASE / "results.json")["panels"]
    output = {}
    for tag, d in read(BASE / "v2.json").items():
        r = solve(d, results[tag])
        output[tag] = r
        print(tag, "rivals", len(r["rows"]), "loss", r["loss"], "minimum", r["minimum"])
    if args.out:
        args.out.write_bytes(canonical(output))
    else:
        need(read(BASE / "repair.json") == output, "repair mismatch")
        print("PASS all v2 panels and fixed-prefix preconditions")
