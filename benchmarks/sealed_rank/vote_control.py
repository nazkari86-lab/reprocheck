"""Score the frozen plurality choices and check all vote-optimal ties with integers."""

import json
from pathlib import Path

HERE = Path(__file__).resolve().parent
STUDY = HERE.parent / "key_sets"


def expect(ok):
    if not ok:
        raise ValueError("vote control mismatch")


def groups(scores, k=5):
    threshold = sorted(scores, reverse=True)[k - 1]
    return [
        [j for j, x in enumerate(scores) if x == v]
        for v in sorted(set(scores), reverse=True)
        if v >= threshold
    ]


def rank_only(name, record, study):
    panel = study["panel"]
    order = record["order"]
    truth = study["reference"]
    fixed = panel["fixed"]
    rows = panel["rows"]
    allowed = [[c for c in range(panel["classes"]) if c != old] for _, old, _ in rows]

    def score(v):
        return [
            x + sum(int(vs[j] == c) for (_, _, vs), c in zip(rows, v, strict=True))
            for j, x in enumerate(fixed)
        ]

    def total(v):
        return sum(vs.count(c) for (_, _, vs), c in zip(rows, v, strict=True))

    def hits(v):
        return sum(x == y for x, y in zip(truth, v, strict=True))

    # Test every necessary comparison directly. Retain only ones with
    # a negative attainable slack. A single nonnegative price suffices
    # to certify the score optimum on the two nontrivial panels.
    def delta(v, c, claim):
        a, b, _ = claim
        return int(v[a] == c) - int(v[b] == c)

    def initial(claim):
        a, b, t = claim
        return fixed[a] - fixed[b] - t

    def quantities(claim):
        return [
            min(delta(v, c, claim) for c in d) for d, (_, _, v) in zip(allowed, rows, strict=True)
        ]

    place = {v: i for i, tier in enumerate(order) for v in tier}
    live = []
    for a in place:
        for b in range(len(fixed)):
            if a == b or place[a] > place.get(b, len(order)):
                continue
            claim = (a, b, int(place[a] != place.get(b)))
            if initial(claim) + sum(quantities(claim)) < 0:
                live.append(claim)
    un = [min(d, key=lambda c: -v.count(c)) for d, (_, _, v) in zip(allowed, rows, strict=True)]
    expect(un == record["unrestricted"])
    expect((groups(score(un)) == order) == record["unrestricted_feasible"])
    key = record["vote"]
    expect(groups(score(key)) == order and all(c in d for c, d in zip(key, allowed, strict=True)))
    bound = total(key)
    # Hints from a continuous LP. No reliance on numerical tolerances.
    prices = {"redux": {(31, 41, 1): 5}, "human-4070": {(75, 74, 1): 8}}.get(name, {})
    expect(set(prices) <= set(live))
    upper = sum(initial(claim) * price for claim, price in prices.items())
    table = {tuple(initial(cl) for cl in live): (0, 0, 1)}
    for d, (_, _, vs), ref in zip(allowed, rows, truth, strict=True):
        values = {
            c: vs.count(c) + sum(price * delta(vs, c, e) for e, price in prices.items()) for c in d
        }
        upper += max(values.values())
        updated = {}
        for c in d:
            if values[c] != max(values.values()):
                continue
            change = int(c == ref)
            for slacks, (least, most, count) in table.items():
                after = tuple(x + delta(vs, c, cl) for x, cl in zip(slacks, live, strict=True))
                low, high, n = updated.get(after, (len(rows) + 1, -1, 0))
                updated[after] = (min(low, least + change), max(high, most + change), n + count)
        table = updated
    expect(upper == bound)
    valid = [
        v
        for gaps, v in table.items()
        if all(x >= 0 and (x == 0 or cl not in prices) for cl, x in zip(live, gaps, strict=True))
    ]
    low, high = min(x[0] for x in valid), max(x[1] for x in valid)
    expect(low <= hits(key) <= high)
    return dict(
        edited=len(rows),
        panel_only=hits(un),
        panel_vote_support=total(un),
        rank_vote_support=bound,
        rank_hits=hits(key),
        rank_min=low,
        rank_max=high,
        rank_optima=str(sum(v[2] for v in valid)),
        panel_vote_feasible=record["unrestricted_feasible"],
    )


def linked(folder):
    result = {}
    for name, study in json.loads((STUDY / "panels.json").read_bytes()).items():
        record = json.loads((HERE / "centers.json").read_bytes())[name]
        data = rank_only(name, record, study)
        blocks = json.loads((folder / name / "linked.json").read_bytes())["blocks"]
        responses = {i: v for i, _, v in study["panel"]["rows"]}
        reference = {i: c for i, c in zip(responses, study["reference"], strict=True)}
        chosen = {}
        low = high = 0
        for block in blocks:
            ids = block["items"]

            def votes(opt):
                return sum(responses[i].count(x) for i, x in zip(ids, opt, strict=True))

            best = max(map(votes, block["options"]))
            winners = [opt for opt in block["options"] if votes(opt) == best]
            matches = [
                sum(reference[i] == x for i, x in zip(ids, opt, strict=True)) for opt in winners
            ]
            low += min(matches)
            high += max(matches)
            chosen.update(zip(ids, min(winners), strict=True))
        expect(chosen.keys() == reference.keys())
        data.update(
            linked_hits=sum(chosen[i] == reference[i] for i in reference),
            linked_min=low,
            linked_max=high,
        )
        result[name] = data
    return result


if __name__ == "__main__":
    import argparse

    ap = argparse.ArgumentParser()
    ap.add_argument("--folder", type=Path, required=True)
    ap.add_argument("--create", action="store_true")
    opt = ap.parse_args()
    values = linked(opt.folder)
    for name, row in values.items():
        print(name, row)
    path = HERE / "votes.json"
    data = (json.dumps(values, sort_keys=True, indent=2) + "\n").encode()
    if opt.create:
        with path.open("xb") as f:
            f.write(data)
    expect(data == path.read_bytes())
