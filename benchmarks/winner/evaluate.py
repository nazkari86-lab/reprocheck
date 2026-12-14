"""Compare the release implementation on raw keys with registered controls and external scores."""

import argparse
from collections import Counter
from fractions import Fraction as F
from functools import lru_cache
import json
import math
from pathlib import Path

import pyarrow.parquet as pq
from reprocheck.winner import _assess, DELTA, ROW, transfer, bound, frontier
from outcomes import LOCK, answers, panel
from inputs import PLAN, MODELS, HERE, BASE, collect, get, need, encode, sha, save, groups


@lru_cache
def baseline(t):
    rate = ROW if t <= 3 else F(1189, 1000)
    need(rate**t <= 2, "control budget")
    delta = DELTA / sum(rate**k for k in range(t))
    curve = [F(0)]
    while curve[-1] < 1:
        curve.append(transfer(curve[-1], rate, delta))
    return curve


def audit(names, rows, ids, key, b):
    leader, p, detail = _assess(names, rows, ids, key, b, True)
    hits = detail["hits"]
    info = dict(hits=hits, leader=leader, exact=str(p), radius=detail["blocks_to_lose"])
    if leader is None:
        return dict(**info, controls=["0"] * 4, separate="0", limiting=None)
    w = names.index(leader)
    points = []
    for v in range(3):
        if w == v:
            continue
        loss = Counter()
        for g, y, row in zip(ids, key, rows, strict=True):
            if row[w] != row[v]:
                loss[g] += 1 + int(row[w] == y) - int(row[v] == y)
        points.extend(frontier(hits[w] - hits[v], sorted(loss.values(), reverse=True), b))
    controls = []
    for t in range(1, 5):
        curve = baseline(t)
        controls.append(curve[min(len(curve) - 1, min(i + t * j for i, j in points))])
    separate = min(bound(i, j) for i, j in points if i * j == 0)
    need(max(controls) <= p <= separate and bool(p) == (detail["blocks_to_lose"] > b), "envelope")
    cert = detail["limit"]
    limiting = None
    if cert:
        v = names.index(cert["rival"])
        changed = set(cert["paid_blocks"] + cert["free_blocks"])
        edits = set(cert["paid_rows"])
        after = [
            row[v] if g in changed or k in edits else y
            for k, (row, g, y) in enumerate(zip(rows, ids, key, strict=True))
        ]
        margin = sum(
            int(row[w] == y) - int(row[v] == y) for row, y in zip(rows, after, strict=True)
        )
        order = cert["order_to_boundary"]
        need(
            margin <= 0
            and order.count("R") == len(edits)
            and order.count("B") == len(cert["paid_blocks"])
            and len(cert["free_blocks"]) <= b,
            "invalid witness",
        )
        limiting = dict(rival=names[v], order=order)
    return dict(
        **info, controls=list(map(str, controls)), separate=str(separate), limiting=limiting
    )


def scores(folder, tasks):
    table = folder / "configs.parquet"
    url = BASE.removesuffix("/model_predictions") + "/configs.parquet"
    need(
        sha(get(url, table, 27000000))
        == "6d815d406e0a69d0c1ec1910ac1a9c5b0142ef821bb4a9a544244e006350836f",
        "configs",
    )
    data = pq.read_table(
        table,
        filters=[("fold", "=", 0), ("dataset", "in", list(tasks)), ("framework", "in", MODELS)],
        columns=["dataset", "tid", "framework", "metric", "metric_error", "problem_type"],
    )
    known = {}
    for r in data.to_pylist():
        name = r["dataset"]
        k = (name, r["framework"])
        need(
            k not in known
            and PLAN["tasks"][name][0] == r["tid"]
            and r["metric"] == "log_loss"
            and r["problem_type"] == "multiclass",
            str(k) + " " + r["metric"],
        )
        known[k] = r["metric_error"]
    return known


def run(folder, config, record):
    raw = (HERE / "forecast.json").read_bytes()
    need(sha(raw) == LOCK, "forecast")
    forecast = json.loads(raw)["tasks"]
    observed = json.loads((HERE / "observed.json").read_bytes())["tasks"]
    known = scores(config, observed)
    alignment = {}
    results = {}
    deviations = []
    for name, stats in observed.items():
        item = forecast[name]
        vectors = []
        need(encode(collect(folder / "public", name, vectors)) == encode(item), "input drift")
        key, src = answers(folder / "truth", name, item)
        need(src == stats["source"], "answers drift")
        align = []
        for col, model in zip(vectors, MODELS, strict=True):
            ref = known[name, model]
            raw_loss = -math.fsum(
                math.log(max(probs[y], 1e-15)) for probs, y in zip(col, key, strict=True)
            ) / len(key)
            stable = -math.fsum(
                math.log(max(probs[y], 1e-7)) for probs, y in zip(col, key, strict=True)
            ) / len(key)
            zeros = sum(probs[y] == 0 for probs, y in zip(col, key, strict=True))
            deviations.append(abs(ref - raw_loss))
            align.append([round(x, 10) for x in [ref, raw_loss, stable, zeros]])
        alignment[name] = align
        entry = {}
        for k, cols in PLAN["panels"].items():
            names = [MODELS[c].split("_")[0] for c in cols]
            rows = panel(item, cols)
            for mode, b in [("hash", 1), ("hash", 0), ("stress", 1)]:
                ids = groups(name, rows, mode == "stress")
                entry[f"{k}-{mode}-{b}"] = audit(names, rows, ids, key, b)
        results[name] = entry
    print(
        len(deviations),
        "scores, max error",
        max(deviations),
        "error > .001",
        sum(x > 0.001 for x in deviations),
    )
    save("alignment", alignment, record)
    save("results", results, record)
    for key in next(iter(results.values())):
        ds = [x[key] for x in results.values()]
        exact = [F(d["exact"]) for d in ds]
        uniform = [F(d["controls"][0]) for d in ds]
        best = [max(map(F, d["controls"])) for d in ds]
        print(
            key,
            [round(float(sum(a) * 100 / len(ds)), 6) for a in (exact, uniform, best)],
            "higher",
            sum(a > b for a, b in zip(exact, best, strict=True)),
            "mixed",
            sum(F(d["separate"]) > F(d["exact"]) for d in ds),
        )


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("folder", type=Path)
    ap.add_argument("config", type=Path)
    ap.add_argument("--record", action="store_true")
    args = ap.parse_args()
    run(args.folder, args.config, args.record)
