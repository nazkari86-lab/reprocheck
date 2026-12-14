"""After outcomes are fixed, compare every reconstructed ROC AUC to TabRepo."""

import argparse
from fractions import Fraction
from itertools import groupby
import json
from pathlib import Path
import struct

import pyarrow.parquet as pq

from holdout import PAIRS
from outcomes import answers
from predictions import HERE, BASE, MODELS, TASKS, freeze, get, need, read_task, sha


def auc(values, labels):
    # Twice the number of strictly concordant positive-negative pairs plus ties.
    total = ties = neg = 0
    for _, items in groupby(sorted(zip(values, labels, strict=True)), key=lambda p: p[0]):
        bits = [int(t[1]) for t in items]
        plus = sum(bits)
        minus = len(bits) - plus
        total += plus * neg
        ties += plus * minus
        neg += minus
    return Fraction(2 * total + ties, 2 * neg * (len(labels) - neg))


def check(folder, record):
    path = folder / "configs.parquet"
    raw = get(BASE.removesuffix("/model_predictions") + "/configs.parquet", path, 27000000)
    need(
        sha(raw) == "6d815d406e0a69d0c1ec1910ac1a9c5b0142ef821bb4a9a544244e006350836f",
        "published table changed",
    )
    table = pq.read_table(
        path,
        filters=[
            ("fold", "in", [0, 1]),
            ("dataset", "in", list(TASKS)),
            ("framework", "in", [s for v in PAIRS.values() for s in v]),
        ],
        columns=["dataset", "fold", "framework", "metric", "metric_error", "tid", "problem_type"],
    )
    expected = {}
    for row in table.to_pylist():
        name = row["dataset"]
        key = (name, row["fold"], row["framework"])
        need(
            row["tid"] == TASKS[name][0]
            and row["metric"] == "roc_auc"
            and row["problem_type"] == "binary"
            and key not in expected,
            "metric row",
        )
        expected[key] = row["metric_error"]
    scores = {}
    for fold, pairs in enumerate(({"repeat": MODELS}, PAIRS)):
        suffix = "1" if fold else ""
        data = folder / ("public" + suffix)
        meta = json.loads((HERE / ("follow_inputs.json" if fold else "inputs.json")).read_bytes())
        for name in TASKS:
            for j, (k, models) in enumerate(pairs.items()):
                info, vec = read_task(data, name, False, fold, models, 2 * j)
                need(info == (meta[name][k] if fold else meta[name]), "prediction mismatch")
                if not vec:
                    continue
                y, _ = answers(folder / ("truth" + suffix), name, info["rows"], fold)
                directory = data / name
                code = {"float32": "<f", "float16": "<e"}[
                    json.loads((directory / "metadata.json").read_bytes())["dtype"]
                ]
                for i, model in enumerate(models):
                    err = expected[name, fold, model]
                    payload = (directory / f"model{2 * j + i}.bin").read_bytes()
                    values = [v for (v,) in struct.iter_unpack(code, payload)]
                    score = auc(values, y)
                    scores[f"{name}/{fold}/{model}"] = [
                        str(score),
                        err,
                        abs(float(1 - score) - err),
                    ]
    freeze("auc", scores, record)
    print(
        len(scores),
        "metrics, max absolute error",
        max(x[2] for x in scores.values()),
        "exceeding 1e-6",
        sum(x[2] > 1e-6 for x in scores.values()),
    )


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("folder", type=Path)
    ap.add_argument("--record", action="store_true")
    args = ap.parse_args()
    check(args.folder, args.record)
