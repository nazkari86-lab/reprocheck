"""Post-lock ROC AUC checks using the original probability vectors."""

import argparse
import json
from pathlib import Path
import struct

import pyarrow.parquet as pq

from inputs import PAIRS, ROOT, TASKS, freeze, need, sha, views
from outcomes import BASE, answers, get
from metrics import auc


def check(folder, previous, record):
    table = previous / "configs.parquet"
    url = BASE.removesuffix("/model_predictions") + "/configs.parquet"
    need(
        sha(get(url, table, 27000000))
        == "6d815d406e0a69d0c1ec1910ac1a9c5b0142ef821bb4a9a544244e006350836f",
        "metric object",
    )
    dataset = pq.read_table(
        table,
        filters=[
            ("fold", "=", 2),
            ("dataset", "in", list(TASKS)),
            ("framework", "in", sum(PAIRS.values(), [])),
        ],
        columns=["dataset", "tid", "framework", "metric", "metric_error", "problem_type"],
    )
    known = {}
    for row in dataset.to_pylist():
        name = row["dataset"]
        k = (name, row["framework"])
        need(
            k not in known
            and TASKS[name][0] == row["tid"]
            and row["metric"] == "roc_auc"
            and row["problem_type"] == "binary",
            "unexpected metric",
        )
        known[k] = row["metric_error"]
    raw = json.loads((ROOT / "inputs.json").read_bytes())
    actual = json.loads((ROOT / "observed.json").read_bytes())
    public = folder / "public"
    scores = {}
    for name in TASKS:
        labels, ref = answers(folder / "truth", name, raw[name]["transfer"]["rows"], 2)
        need(ref == actual[name]["source"], "source mismatch")
        dtype = json.loads((public / name / "metadata.json").read_bytes())["dtype"]
        code = {"float16": "<e", "float32": "<f"}[dtype]
        for j, (key, (meta, vectors)) in enumerate(views(public, name).items()):
            need(meta == raw[name][key], "prediction source")
            for i, pred in enumerate(vectors):
                model = PAIRS[key][i]
                data = (public / name / f"model{2 * j + i}.bin").read_bytes()
                v = auc([x for (x,) in struct.iter_unpack(code, data)], labels)
                error = known[name, model]
                need(
                    actual[name]["hits"][key][i]
                    == sum(a == b for a, b in zip(pred, labels, strict=True)),
                    "hit drift",
                )
                scores[name + "/" + model] = [str(v), error, abs(float(1 - v) - error)]
    freeze("auc", scores, record)
    print(
        len(scores),
        "metrics, maximum error",
        max(x[-1] for x in scores.values()),
        "exceeding 1e-6",
        sum(x[-1] > 1e-6 for x in scores.values()),
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("folder", type=Path)
    parser.add_argument("previous", type=Path)
    parser.add_argument("--record", action="store_true")
    args = parser.parse_args()
    check(args.folder, args.previous, args.record)
