"""Check all registered upper bounds with integer sums, separate from optimization."""

import argparse
import json
from itertools import combinations
from pathlib import Path

from reader import check, validate, groups, analyze, sha

HERE = Path(__file__).resolve().parent
MODES = ("open", "pairs", "joint")


def load(name):
    return json.loads((HERE / (name + ".json")).read_bytes())


def raw(panel, truth):
    scores = panel["fixed"].copy()
    check(len(truth) == len(panel["rows"]), "length")
    for (_, old, values), t in zip(panel["rows"], truth, strict=True):
        check(type(t) is int and 0 <= t < panel["classes"] and t != old, "truth")
        scores = [z + (v == t) for z, v in zip(scores, values, strict=True)]
    return scores


def constraints(row, k):
    panel, key = row["panel"], row["reference"]
    hits = raw(panel, key)
    check(hits == row["hits"], "hits")
    order = groups(hits, k)
    pairs = []
    for r, g in enumerate(order):
        if r > 0:
            pairs.append((order[r - 1][0], g[0], 1))
        for b in g[1:]:
            pairs.extend([(g[0], b, 0), (b, g[0], 0)])
    outsiders = sorted(set(range(len(hits))).difference(*order))
    pairs.extend((order[-1][0], j, 1) for j in outsiders)
    slack = [hits[a] - hits[b] - t for a, b, t in pairs]
    costs = []
    for (_, old, pred), x in zip(panel["rows"], key, strict=True):

        def effect(c, a, b):
            return int(pred[a] == c) - int(pred[b] == c)

        costs.append(
            {
                c: [effect(x, a, b) - effect(c, a, b) for a, b, _ in pairs]
                for c in range(panel["classes"])
                if c not in (x, old)
            }
        )
    return order, slack, costs


def dot(a, b):
    return sum(x * y for x, y in zip(a, b, strict=True))


def nonneg(seq):
    return all(type(v) is int and v >= 0 for v in seq)


def bound(mode, r, slack, costs):
    cert = r["bound"]
    check(set(cert) == {"weights", "scale"}, "archive uses root bounds only")
    w, s = cert["weights"], cert["scale"]
    check(nonneg(w + [s]) and s > 0, "price")
    total = dot(slack, w)
    for table in costs:
        if not table:
            continue
        if mode == "open":
            price = dot(w, [max(0, *col) for col in zip(*table.values(), strict=True)])
        elif mode == "pairs":
            price = min(dot(w, [max(0, x) for x in loss]) for loss in table.values())
        else:
            price = min(dot(w, loss) for loss in table.values())
        total += max(0, s - price)
    check(len(costs) - total // s == r["lower"] == r["fixed"], "nonmatching integer bound")


def switch_bound(record, slack, costs):
    cert = record["bound"]
    weights, charges, scale = cert["claims"], cert["items"], cert["scale"]
    n = len(costs)
    check(nonneg(weights + charges + [scale]) and scale > 0 and len(charges) == n, "dual")
    active = [(i, w) for i, w in enumerate(weights) if w]
    count = 0
    for i, table in enumerate(costs):
        for loss in table.values():
            fee = charges[i] + sum(w * max(0, loss[t]) for t, w in active)
            check(fee >= (n + 2) * scale, "underpriced single")
            count += 1
    for i, j in combinations(range(n), 2):
        fees = charges[i] + charges[j]
        for a in costs[i].values():
            for b in costs[j].values():
                check(
                    fees + sum(w * max(0, a[t] + b[t]) for t, w in active) >= (2 * n + 3) * scale,
                    "underpriced pair",
                )
                count += 1
    score = (n - record["fixed"]) * (n + 1) + record["switches"]
    check(
        score
        == record["objective"]
        == record["upper"]
        == (dot(slack, weights) + sum(charges)) // scale,
        "switch bound",
    )
    return count


def language(mode, row, r, extra=None):
    panel, key = row["panel"], row["reference"]
    ids = [a[0] for a in panel["rows"]]
    if mode in ("joint", "extended"):
        opts = [key, r["alternative"]]
        if extra:
            opts.extend(extra)
        return {"blocks": [{"items": ids, "options": sorted({tuple(v) for v in opts})}]}
    blocks = []
    if mode == "linked":
        covered = set()
        for change in r["changes"]:
            check(
                len(change) in (1, 2)
                and all(type(i) is int and 0 <= i < len(ids) and v != key[i] for i, v in change),
                "switch shape",
            )
            ref = [key[i] for i, _ in change]
            names = [ids[i] for i, _ in change]
            alt = [v for _, v in change]
            covered.update(names)
            blocks.append({"items": names, "options": sorted([ref, alt])})
        blocks.extend(
            {"items": [i], "options": [[v]]}
            for i, v in zip(ids, key, strict=True)
            if i not in covered
        )
        blocks.sort(key=lambda b: b["items"])
    else:
        for (item, old, _), a, b in zip(panel["rows"], key, r["alternative"], strict=True):
            check(type(b) is int and b != old and 0 <= b < panel["classes"], "alternate")
            allowed = sorted({a, b})
            if mode == "open" and a != b:
                allowed = sorted(set(range(panel["classes"])) - {old})
            blocks.append({"items": [item], "options": [[x] for x in allowed]})
    return {"blocks": blocks}


def run(folder=None):
    outputs = {}
    main = load("results")
    local = load("switches")
    count = checked = total = 0
    for name, row in load("panels").items():
        panel, key = row["panel"], row["reference"]
        truth = {q[0]: v for q, v in zip(panel["rows"], key, strict=True)}
        outputs[name] = {}
        for k in (5, 1, 10):
            order, slack, costs = constraints(row, k)
            case = main[f"{name}-{k}"]
            check(
                order == case["order"] and groups(row["original"], k) == case["original"], "target"
            )
            modes = list(MODES)
            if k == 5:
                modes.append("linked")
                total += switch_bound(local[name], slack, costs)
                if local[name]["extra"]:
                    modes.append("extended")
            for mode in modes:
                r = (
                    local[name]
                    if mode == "linked"
                    else case["joint" if mode == "extended" else mode]
                )
                if mode in MODES:
                    bound(mode, r, slack, costs)
                    count += 1
                doc = language(mode, row, r, local[name]["extra"] if mode == "extended" else None)
                doc = json.loads(json.dumps(doc))
                check_result = validate(panel, doc, k)
                check(check_result["order"] == order, "order mismatch")
                checked += 1
                stats = analyze(doc["blocks"], truth)
                if mode == "extended":
                    check(not stats["fixed"], "additional key failed")
                else:
                    check(len(stats["fixed"]) == r["fixed"], "fixed")
                    check(
                        stats["worlds"]
                        == (str(1 << r["switches"]) if mode == "linked" else r["worlds"]),
                        "size",
                    )
                if k == 5:
                    outputs[name][mode] = stats
                    if folder:
                        directory = folder / name
                        check(
                            json.loads((directory / "panel.json").read_bytes()) == panel,
                            "export panel",
                        )
                        check(
                            json.loads((directory / (mode + ".json")).read_bytes()) == doc,
                            "export options",
                        )
            if k == 5:
                print(
                    name,
                    [
                        (m, len(v["fixed"]), v["observed"]["others"] if v["observed"] else None)
                        for m, v in outputs[name].items()
                    ],
                )
    check(count == 54 and len(outputs) == 6 and checked == 61, "coverage")
    print(
        "PASS", count, "bounds,", checked, "certificates, all", total, "single and double changes"
    )
    return outputs


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--folder", type=Path)
    ap.add_argument("--create", action="store_true")
    opt = ap.parse_args()
    blob = (json.dumps(run(opt.folder), sort_keys=True, separators=(",", ":")) + "\n").encode()
    path = HERE / "one.json"
    if opt.create:
        with path.open("xb") as f:
            f.write(blob)
    check(path.read_bytes() == blob, "diagnostic drift")
    print("MATCH one", sha(blob))
