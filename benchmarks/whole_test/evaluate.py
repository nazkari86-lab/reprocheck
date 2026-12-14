"""Retrieve separate answer objects only after checking frozen public records."""

from fractions import Fraction as F
from concurrent.futures import ThreadPoolExecutor
import argparse
import json
from pathlib import Path

from forecast import PINS, pinned
from inputs import PAIRS, PLAN, ROOT, TASKS, PREV, encode, freeze, need, sha, views
from outcomes import answers

LOCK = "38f0b338b4b99977fc176249659cb818de8a615f40b750286ecb887d7cf3a886"


def score(d, g, setting, profiles):
    if not setting:
        return [F(0)] * 3
    row = profiles[setting]
    need(d >= row["m"] + 2 and row["parity"] == d % 2 and g % 2 == d % 2, "setting")
    ref = row["reference"]
    period = ref["period"]
    residue = ((d - g) // 2 - d // 2) % period
    a = F(row["protected"]["p"][min(8, g // 2)])
    b = F(ref["periods"][str(period)]["scale"]) * int(residue > d % 2)
    c = F(ref["direct"]["scale"]) * int(g >= 2)
    need(g >= 2 or not any((a, b, c)), "false positive")
    return [a, b, c]


def summarize(tasks, results, profiles, key, setting):
    rows = {}
    for name, item in tasks.items():
        d = item["d"]
        a, b = results[name]["hits"][key]
        g = abs(a - b)
        choice = item["selected"][setting]
        rs = score(d, g, choice, profiles)
        rows[name] = dict(d=d, g=g, active=bool(choice), values=list(map(str, rs)))
    sums = [sum(F(row["values"][j]) for row in rows.values()) for j in range(3)]
    macro = [x / len(rows) for x in sums]
    delta = macro[0] - macro[1]
    stats = {}
    for parity in range(2):
        group = [x for x in rows.values() if x["d"] % 2 == parity and x["active"]]
        stats[str(parity)] = dict(n=len(group), expected=str(sum(F(x["values"][0]) for x in group)))
    return dict(
        tasks=rows,
        macro=list(map(str, macro)),
        delta=str(delta),
        guarded=sum(not r["active"] for r in rows.values()),
        direct_gaps=sum(r["g"] >= 2 for r in rows.values()),
        by_parity=stats,
        beyond32=sum(x["d"] > 32 for x in rows.values()),
    )


def run(folder, old, record):
    rows, meta = pinned()
    raw = (ROOT / "forecast.json").read_bytes()
    need(sha(raw) == LOCK, "forecast lock")
    fixed = json.loads(raw)
    need(fixed["pins"] == PINS, "wrong profiles")
    tasks = fixed["tasks"]
    prior = [json.loads((PREV / (s + "observed.json")).read_bytes()) for s in ["", "follow_"]]
    prior_meta = [json.loads((PREV / (s + "inputs.json")).read_bytes()) for s in ["", "follow_"]]
    dest = folder / "truth"
    dest.mkdir(exist_ok=True)

    def one(name):
        data = views(folder / "public", name)
        n = meta[name]["transfer"]["rows"]
        ids = set()
        labels, source = answers(dest, name, n, 2, ids)
        overlap = []
        for i in (0, 1):
            if name not in prior[i]:
                overlap.append(None)
                continue
            previous = set()
            item = prior_meta[i][name]
            old_n = (item["transfer"] if i else item)["rows"]
            path = old / ("truth1" if i else "truth")
            path.mkdir(exist_ok=True, parents=True)
            _, ref = answers(path, name, old_n, i, previous)
            need(ref == prior[i][name]["source"], "old labels")
            overlap.append(len(ids & previous))
        hits = {}
        for key, (info, vec) in data.items():
            need(meta[name][key] == info, "prediction drift")
            if not vec:
                need(name not in tasks[key], "missing prediction")
                continue
            before = tasks[key][name]
            need([before["first"], before["second"]] == vec, "predictions")
            panel = dict(models=PAIRS[key], rows=[a + b for a, b in zip(*vec, strict=True)])
            need(before["panel"] == sha(encode(panel)), "panel hash")
            hits[key] = [sum(x == y for x, y in zip(pred, labels, strict=True)) for pred in vec]
        return name, dict(hits=hits, source=source, overlap=overlap)

    with ThreadPoolExecutor(max_workers=4) as pool:
        results = dict(pool.map(one, sorted(TASKS)))
    freeze("observed", results, record)
    print(
        "overlap with prior folds",
        [sum(d["overlap"][i] or 0 for d in results.values()) for i in range(2)],
    )
    reports = {}
    for key, table in tasks.items():
        reports[key] = {}
        for name in PLAN["settings"]:
            row = summarize(table, results, rows, key, name)
            reports[key][name] = row
            print(
                key,
                name,
                "averages",
                *(round(float(F(v)), 7) for v in row["macro"]),
                "delta",
                round(float(F(row["delta"])), 7),
                "guarded",
                row["guarded"],
                "actual gaps",
                row["direct_gaps"],
                "beyond32",
                row["beyond32"],
            )
    targets = [
        all(
            F(rows[f"main/{i}"]["protected"]["lower"]) >= t
            for i, t in enumerate([F(3, 5), F(7, 20)])
        ),
        all(F(x["main"]["delta"]) >= F(1, 50) for x in reports.values()),
    ]
    freeze("results", dict(forecast=LOCK, pairs=reports, targets=targets), record)
    print("criteria", targets)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("folder", type=Path)
    parser.add_argument("previous", type=Path)
    parser.add_argument("--record", action="store_true")
    args = parser.parse_args()
    run(args.folder, args.previous, args.record)
