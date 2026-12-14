"""Open the separate second test fold. Reuse observed labels across counterfactual policies only."""

from concurrent.futures import ThreadPoolExecutor
from fractions import Fraction
from pathlib import Path
import argparse
import json

from holdout import PAIRS, views
from forecast import split
from outcomes import answers, summarize
from predictions import HERE, encode, freeze, need, sha

LOCK = "58aa12262cb3da5cb532953791356ede6ed23588e8f55bcc523890e303d613c2"


def run(public, old, folder, record):
    raw = (HERE / "follow_forecast.json").read_bytes()
    need(sha(raw) == LOCK, "second forecast integrity")
    locked = json.loads(raw)
    data = (HERE / "follow_inputs.json").read_bytes()
    need(
        sha(data) == locked["inputs"]
        and sha((HERE / "followup.json").read_bytes()) == locked["plan"],
        "selection drift",
    )
    inputs = json.loads(data)
    original = json.loads((HERE / "observed.json").read_bytes())
    folder.mkdir(parents=True, exist_ok=True)

    def one(name):
        details = views(public, name)
        n = inputs[name]["transfer"]["rows"]
        ids = set()
        labels, source = answers(folder, name, n, 1, ids)
        overlap = None
        if name in original:
            prev = set()
            old_n = json.loads((HERE / "inputs.json").read_bytes())[name]["rows"]
            _, reference = answers(old, name, old_n, 0, prev)
            need(reference == original[name]["source"], "original source drift")
            overlap = len(prev & ids)
        results = {}
        for key, (meta, vec) in details.items():
            need(inputs[name][key] == meta, "prediction drift")
            if not vec:
                need(name not in locked["pairs"][key], "registered mismatch")
                continue
            x, y = vec
            preset = locked["pairs"][key][name]
            need([x, y] == [preset["first"], preset["second"]] and len(x) == len(y) == n, "columns")
            hits = []
            for (indices, d), (size, expected, token, draw) in zip(
                split(name, x, y), preset["panels"], strict=True
            ):
                panel = dict(models=PAIRS[key], rows=[x[j] + y[j] for j in indices])
                need(
                    (size, expected, token, draw) == (len(indices), d, sha(encode(panel)), None),
                    "panel drift",
                )
                hits.append([sum(pred[j] == labels[j] for j in indices) for pred in vec])
            need(
                [sum(t) for t in zip(*hits, strict=True)]
                == [sum(a == b for a, b in zip(pred, labels, strict=True)) for pred in vec],
                "hit totals",
            )
            results[key] = dict(hits=hits)
        return name, dict(source=source, overlap=overlap, pairs=results)

    with ThreadPoolExecutor(max_workers=4) as pool:
        observed = dict(pool.map(one, sorted(inputs)))
    freeze("follow_observed", observed, record)
    print("row ID overlap", sum(x["overlap"] or 0 for x in observed.values()))
    reports = {}
    for key, tasks in locked["pairs"].items():
        reports[key] = {}
        for q, rules in locked["rules"].items():
            trial = {
                name: row["pairs"][key] for name, row in observed.items() if key in row["pairs"]
            }
            need(trial.keys() == tasks.keys(), "task coverage")
            report = summarize(dict(rules=rules, tasks=tasks), trial, LOCK)
            reports[key][q] = report
            print(
                key,
                q,
                len(tasks),
                report["counts"]["n"],
                {k: round(float(Fraction(x)), 6) for k, x in report["macro"].items()},
                "preserve delta",
                round(float(Fraction(report["differences"]["preserve"]["delta"])), 6),
            )
    target = all(v["6"]["target"] for v in reports.values())
    reversal = all(
        Fraction(v["3"]["macro"]["preserve"]) > Fraction(v["3"]["macro"]["unrestricted"])
        for v in reports.values()
    )
    freeze("follow_results", dict(pairs=reports, target=target, reversal=reversal), record)
    print("BOTH TARGET", target, "PRESERVING BETTER ON BOTH", reversal)


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("public", type=Path)
    ap.add_argument("original_labels", type=Path)
    ap.add_argument("new_labels", type=Path)
    ap.add_argument("--record", action="store_true")
    args = ap.parse_args()
    run(args.public, args.original_labels, args.new_labels, args.record)
