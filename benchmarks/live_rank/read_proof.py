"""Read a top-five trace using only the score matrix and disclosed flags.

Python 3.11+, standard library. The optional digest binds the whole
four-file set, including the order of observations.
"""

import argparse
import csv
import io
import json
from hashlib import sha256
from pathlib import Path


def check(condition, why):
    if not condition:
        raise ValueError(why)


def ranking(hits):
    out = []
    left = 5
    for x in sorted(set(hits), reverse=True):
        group = [i for i, v in enumerate(hits) if v == x]
        out.append(group)
        left -= len(group)
        if left <= 0:
            return out
    raise ValueError("five models required")


def constraints(tiers, n):
    pairs = []
    for i, team in enumerate(tiers):
        root = team[0]
        if i:
            pairs.append((tiers[i - 1][0], root, 1))
        for m in team[1:]:
            pairs.extend(((root, m, 0), (m, root, 0)))
    for m in sorted(set(range(n)).difference(*tiers)):
        pairs.append((tiers[-1][0], m, 1))
    return pairs


def parse(matrix, log, small):
    def rows(data):
        return csv.reader(io.StringIO(data.decode("utf-8-sig"), newline=""), strict=True)

    data = rows(matrix)
    header = next(data, [])
    names = header[2:]
    check(
        header[:2] == ["item_id", "batch"]
        and 5 <= len(names) <= 64
        and len(set(header)) == len(header),
        "scores header",
    )
    hits = [set() for _ in names]
    ids = []
    for n, row in enumerate(data):
        check(
            len(row) == len(header) and set(row[2:]) <= {"0", "1"} and row[0] and row[1],
            "bad scores",
        )
        ids.append(row[0])
        for j, cell in enumerate(row[2:]):
            if cell == "1":
                hits[j].add(n)
    index = {k: j for j, k in enumerate(ids)}
    check(len(ids) == len(index) == 1000, "rows")

    def decisions(buf):
        r = rows(buf)
        check(next(r, []) == ["item_id", "exclude"], "trace header")
        result = {}
        for row in r:
            check(len(row) == 2 and row[0] in index and row[1] in ("0", "1"), "bad decision")
            key = index[row[0]]
            check(key not in result, "repeated decision")
            result[key] = int(row[1])
        return result

    return ids, names, hits, decisions(log), decisions(small)


def verify(data):
    ids, names, hits, steps, proof = parse(*data[:3])
    prices = json.loads(data[3])
    check(set(prices) == {"prices"} and proof.items() <= steps.items(), "foreign evidence")
    weights = prices["prices"]
    all_rows = set(range(len(ids)))

    def inspect(known, ask):
        removed = {i for i in known if known[i]}
        unseen = all_rows - known.keys()
        scores = [len(h - removed) for h in hits]
        order = ranking(scores)
        counter = None
        values = [0] * len(ids)
        for a, b, t in constraints(order, len(names)):
            trouble = (hits[a] - hits[b]) & unseen
            gap = scores[a] - scores[b]
            if gap - len(trouble) >= t:
                continue
            if counter is None:
                alternate = ranking([len(h - removed - trouble) for h in hits])
                check(alternate != order, "not a counterexample")
                counter = {
                    "also_drop_ids": [ids[j] for j in sorted(trouble)],
                    "alternative": alternate,
                }
            if ask:
                for i in trouble:
                    values[i] += 1 + 1000 // (1 + gap - t)
        next_item = values.index(max(values)) if counter and ask else None
        return order, next_item, counter

    observations = {}
    previous = None
    for i, b in steps.items():
        tiers, next_item, counter = inspect(observations, True)
        check(i == next_item and counter is not None, "unexpected next request or late stop")
        previous = {"if_kept": tiers, **counter, "next": ids[i]}
        observations[i] = b
    final, _, witness = inspect(observations, False)
    check(witness is None, "trace stops before a decision")
    short, _, witness = inspect(proof, False)
    check(short == final and witness is None, "short proof insufficient")
    claims = constraints(final, len(names))
    check(
        isinstance(weights, list)
        and len(claims) == len(weights)
        and all(type(v) is int and 0 <= v <= 10**12 for v in weights),
        "invalid weights",
    )
    need = 0
    gain = {i: 0 for i in observations}
    for w, (a, b, t) in zip(weights, claims):
        # Before any opening, every loss can stay and every win can go.
        need += w * (len(hits[b] - hits[a]) + t)
        for i, drop in observations.items():
            delta = (i in hits[a]) - (i in hits[b])
            if (delta == 1 and not drop) or (delta == -1 and drop):
                gain[i] += w
    # No smaller subset of this particular trace can supply enough gain.
    best = sum(sorted(gain.values(), reverse=True)[: max(0, len(proof) - 1)])
    check(best < need <= sum(gain[i] for i in proof), "insufficient optimality proof")
    return {
        "verified": True,
        "reviewed": len(steps),
        "proof_rows": len(proof),
        "unopened": len(ids) - len(steps),
        "minimum_within_trace": len(proof),
        "cost_target": need,
        "capacity_one_fewer": best,
        "ranking": [[names[i] for i in group] for group in final],
        "before_last": previous,
    }


def payload(folder, cohort):
    data = [
        (folder / (cohort + suffix)).read_bytes()
        for suffix in (".csv", "-steps.csv", "-proof.csv", "-weights.json")
    ]
    digest = sha256(b"".join(sha256(x).digest() for x in data)).hexdigest()
    return data, digest


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--folder", type=Path, default=Path(__file__).resolve().parent)
    parser.add_argument("--cohort", choices=["initial", "later"], default="later")
    parser.add_argument("--sha256")
    args = parser.parse_args()
    data, pin = payload(args.folder, args.cohort)
    check(args.sha256 in (None, pin), "wrong input digest")
    print(json.dumps({"sha256": pin, **verify(data)}, indent=2))
