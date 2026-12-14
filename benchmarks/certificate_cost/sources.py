"""Reconcile the two prediction panels with all non-attention CIFAR-10H votes."""

import argparse
import csv
import io
import json
import zipfile
from collections import Counter
from pathlib import Path

import numpy as np
from acquire import ROOT, acquire


def require(value, why):
    if not value:
        raise ValueError(why)


def dump(name, result):
    import hashlib

    blob = (json.dumps(result, sort_keys=True, separators=(",", ":")) + "\n").encode()
    output = ROOT / "results" / (name + ".json")
    if not output.exists():
        output.parent.mkdir(exist_ok=True)
        with output.open("xb") as f:
            f.write(blob)
    require(output.read_bytes() == blob, "result changed: " + name)
    print("MATCH", output.name, hashlib.sha256(blob).hexdigest(), flush=True)


def inputs(raw):
    acquire(raw, False)

    def load(name, cols, ma=9):
        data = np.load(raw / (name + ".npy"), allow_pickle=False)
        require(
            data.shape == (10000, cols)
            and data.dtype.kind in "iu"
            and int(data.min()) >= 0
            and int(data.max()) <= ma,
            name,
        )
        return data.astype(np.int64)

    labels = load("oracle", 1).ravel()
    require(np.array_equal(labels, load("other_oracle", 1).ravel()), "different test order")
    votes = load("votes", 10, 10000)
    counts = np.zeros_like(votes)
    attention = 0
    attempts, passed, ordinary = Counter(), Counter(), Counter()
    spec = json.loads((ROOT / "reconciliation.json").read_text())
    with zipfile.ZipFile(raw / "annotations.zip") as archive:
        require(
            archive.namelist() == ["cifar10h-raw.csv"]
            and archive.infolist()[0].file_size < 160000000,
            "unexpected annotation archive",
        )
        with archive.open("cifar10h-raw.csv") as handle:
            for item in csv.DictReader(io.TextIOWrapper(handle, encoding="utf-8-sig", newline="")):
                if item["is_attn_check"] == "1":
                    session = item["annotator_id"]
                    attempts[session] += 1
                    passed[session] += int(item["correct_guess"])
        require(set(attempts.values()) == {10}, "attention trial count")
        removed = {
            s: k
            for k, s in enumerate(
                s
                for s, n in attempts.items()
                if passed[s] * 100 < n * spec["paper"]["cutoff_percent"]
            )
        }
        rejected = np.zeros((len(removed), 10000, 10), dtype=np.int16)
        with archive.open("cifar10h-raw.csv") as handle:
            rows = csv.reader(io.TextIOWrapper(handle, encoding="utf-8-sig", newline=""))
            fields = next(rows)
            # The release spells the documented cifar10_test_set_idx with 'test' twice.
            indices = [
                fields.index(k)
                for k in ("is_attn_check", "true_label", "chosen_label", "cifar10_test_test_idx")
            ]
            for row in rows:
                if row[indices[0]] == "1":
                    attention += 1
                    continue
                check, true, chosen, i = (int(row[j]) for j in indices)
                require(
                    check == 0 and 0 <= i < 10000 and 0 <= chosen < 10 and true == labels[i],
                    "test id, oracle or response mismatch",
                )
                session = row[fields.index("annotator_id")]
                ordinary[session] += 1
                if session in removed:
                    rejected[removed[session], i, chosen] += 1
                else:
                    counts[i, chosen] += 1
    require(set(ordinary) == set(attempts) and set(ordinary.values()) == {200}, "trial counts")
    require(np.array_equal(votes, counts), "filtered counts differ from released votes")
    size = counts.sum(axis=1)
    require(size.min() > 0, "missing votes")
    agrees = counts[np.arange(10000), labels]
    rules = {"majority": 2 * agrees < size, "agreement": 5 * agrees < 4 * size}
    panels = {
        name: load(key, 80) == labels[:, None]
        for name, key in (("5592", "predictions"), ("4070", "other_predictions"))
    }
    dump(
        "alignment",
        {
            "items": len(size),
            "attention_removed": attention,
            "votes": int(size.sum()),
            "sessions": len(attempts),
            "filtered_sessions": len(removed),
            "ordinary_trials": sum(ordinary.values()),
            "affected_by_filter": int(np.any(rejected.sum(axis=0) > 0, axis=1).sum()),
            "paper_minus_archive": spec["paper"]["decisions"] - int(size.sum()),
            "matched_vote_cells": counts.size,
            "vote_range": [int(size.min()), int(size.max())],
            "equal_original_ids": len(size),
            "excluded": {k: int(v.sum()) for k, v in rules.items()},
            "unique_score_columns": {k: len(np.unique(v.T, axis=0)) for k, v in panels.items()},
        },
    )
    return panels, rules, (labels, counts, rejected)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--raw", type=Path, required=True)
    panels, rules, _ = inputs(parser.parse_args().raw)
    print((ROOT / "results/alignment.json").read_text())
