"""Validate observed labels and actual absolute hit gaps for the frozen release rules."""

from collections import Counter, defaultdict
from fractions import Fraction
import argparse
import json
from pathlib import Path

from acquire import PLAN, check, pin
from forecast import predict, tables, records


def validate(folder):
    truth = {}
    diagnostics = {}
    for task, (_, size, *runs) in PLAN["tasks"].items():
        for run in runs:
            answers, cls = records(folder, task, run, True)
            preds, _ = records(folder, task, run)
            check(task not in truth or answers == truth[task], "target misalignment " + task)
            truth[task] = answers
            meta = json.loads((folder / f"{run}.json").read_bytes())["run"]
            accuracy = [
                v for v in meta["output_data"]["evaluation"] if v["name"] == "predictive_accuracy"
            ]
            ids = {}
            for f in range(10):
                ids[f] = [i for i in range(size) if answers[i][0] == f]
            diagnostics[str(run)] = {}
            for x in accuracy:
                f = int(x["fold"]) if "fold" in x else -1
                rows = ids[f] if f >= 0 else list(range(size))
                hits = sum(answers[i][1] == preds[i][1] for i in rows)
                check(
                    abs(hits / len(rows) - float(x["value"])) <= 1e-6,
                    f"accuracy disagreement {run} fold {f} {hits}/{len(rows)} {x['value']}",
                )
                diagnostics[str(run)][str(f)] = [hits, len(rows)]
            check(len(diagnostics[str(run)]) == 11, "missing accuracy " + str(run))
        truth[task] = {i: str(cls.index(v)) for i, (_, v) in truth[task].items()}
    return truth, diagnostics


def stats(forecast, actual, known):
    tasks = defaultdict(Counter)
    fair = defaultdict(Counter)
    for name, (_, d, blocks) in forecast["panels"].items():
        task = name.split("/")[0]
        gap = actual[name]
        check(gap <= d and gap % 2 == d % 2, "unreachable")
        tt = tasks[task]
        tt["n"] += 1
        tt["whole"] += int(blocks == 1)
        for method, rule in forecast["rules"][f"{d}/{known}"].items():
            issued = int(gap in rule["gaps"])
            check(not issued or gap >= 2, "false claim")
            check(method == "direct" or rule["admissible"], "unsafe release")
            tt[method] += issued
            tt["whole_" + method] += issued * int(blocks == 1)
            tt["unsafe_" + method] += int(not rule["admissible"])
            fair[task][method] += Fraction(rule["fair_probability"])
    total = {k: sum(t[k] for t in tasks.values()) for k in next(iter(tasks.values()))}
    methods = next(iter(fair.values())).keys()
    macro = {}
    design = {}
    for m in methods:
        macro[m] = sum(Fraction(v[m], v["n"]) for v in tasks.values()) / len(tasks)
        design[m] = sum(fair[t][m] / v["n"] for t, v in tasks.items()) / len(tasks)
    return dict(
        tasks=tasks,
        total=total,
        macro={k: str(v) for k, v in macro.items()},
        design={k: str(v) for k, v in design.items()},
        target_parity=macro["optimal"] - macro["parity"] >= Fraction(1, 10),
        target_modular=macro["optimal"] > macro["modular"],
    )


def run(folder, create):
    views = tables(folder)
    frozen = predict(views)
    pin("forecast", frozen, False)
    targets, metrics = validate(folder)
    actual = {}
    for name, p in views.items():
        task = name.split("/")[0]
        counts = [
            sum(r[j] == targets[task][i] for r, i in zip(p["rows"], p["ids"], strict=True))
            for j in (0, 1)
        ]
        actual[name] = abs(counts[0] - counts[1])
    pin("observed", dict(gaps=actual, accuracies=metrics), create)
    pin("results", {str(s): stats(frozen, actual, s) for s in (0, 1, 2)}, create)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("folder", type=Path)
    parser.add_argument("--create", action="store_true")
    args = parser.parse_args()
    run(args.folder, args.create)
