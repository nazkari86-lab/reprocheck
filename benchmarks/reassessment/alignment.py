"""Join original predictions without looking at any revised target."""

import csv
from decimal import Decimal
from pathlib import Path

import numpy as np

from fetch import acquire, require

N = 50000
NAMES = ["DINO", "ResNet50", "SimCLR", "ViT"]


def read_named(raw: Path):
    columns = []
    for name in NAMES:
        pred = {}
        with (raw / (name + ".csv")).open(newline="", encoding="utf-8-sig") as f:
            rows = csv.reader(f, strict=True)
            require(
                next(rows) == ["file_name", "predicted_class", "predicted_probability"],
                "named schema",
            )
            for key, guess, _ in rows:
                require(key not in pred and 0 <= int(guess) < 1000, "named entry")
                pred[key] = int(guess)
        require(len(pred) == N, "coverage")
        columns.append([pred[f"ILSVRC2012_val_{i:08}.JPEG"] for i in range(1, N + 1)])
    return np.array(columns, dtype=np.int16).T.copy()


def agreement(labels, models, other, order):
    # Center within original class before comparing per-item difficulty.
    def centered(p):
        v = (p == labels[:, None]).mean(axis=1)[order].reshape(1000, 50)
        z = v - v.mean(axis=1, keepdims=True)
        return z / np.sqrt((z * z).sum())

    u, w = centered(models), centered(other)
    corr = float(np.sum(u * w))
    rng = np.random.RandomState(20271214)
    shuffled = []
    for _ in range(19):
        perm = np.stack([rng.permutation(r) for r in u])
        shuffled.append(float(np.sum(perm * w)))
    matches = []
    for j in range(other.shape[1]):
        counts = (models == other[:, j, None]).sum(axis=0)
        matches.append(
            {
                "name": NAMES[j],
                "best": int(counts.max()),
                "column": int(counts.argmax()),
                "exact": np.flatnonzero(counts == N).tolist(),
            }
        )
    return {
        "correlation": round(corr, 8),
        "controls": [round(x, 8) for x in shuffled],
        "passed": corr > 0.45 and corr - max(shuffled) >= 0.40,
        "matches": matches,
    }


def compare_code(raw, orig, models, named):
    rows = [line.rsplit(",", 1) for line in (raw / "overview.csv").read_text().splitlines()]
    hits = (models == orig[:, None]).sum(axis=0)
    require(
        len(rows) == 102
        and all(Decimal(v) * N == int(n) for (_, v), n in zip(rows, hits, strict=True)),
        "overview",
    )
    anomaly = []
    for i, v in enumerate(models.T):
        ids = np.unique(v)
        require(np.array_equal(ids, np.arange(1000) + ids[0]), "coverage")
        if ids[0] != 0:
            anomaly.append(i)
    require(
        anomaly == [58] and models[:, 58].min() == -1 and rows[58][0] == "ResNet 50",
        "expected encoding",
    )
    z = models[:, 58]
    before, after = z == orig, z + 1 == orig
    delta = np.bincount(orig[after], minlength=1000) - np.bincount(orig[before], minlength=1000)

    def stats(v):
        n = int((v == orig).sum())
        return {
            "hits": n,
            "rank": int(1 + np.sum(np.delete(hits, 58) > n)),
            "matches_named": (named == v[:, None]).sum(axis=0).tolist(),
        }

    return {
        "column": 58,
        "name": rows[58][0],
        "low_count": int((z == -1).sum()),
        "literal": stats(z),
        "shifted": stats(z + 1),
        "checked_overview": len(rows),
        "class_gains": int((delta > 0).sum()),
        "class_losses": int((delta < 0).sum()),
        "class_ties": int((delta == 0).sum()),
        "unique_columns": len(np.unique(models.T, axis=0)),
    }


def aligned(raw, fetch=False):
    digests = acquire(raw, fetch=fetch)
    vocab = (raw / "imagenet_lsvrc_2015_synsets.txt").read_text().splitlines()
    syn = (raw / "imagenet_2012_validation_synset_labels.txt").read_text().splitlines()
    require(len(vocab) == 1000 and sorted(set(vocab)) == vocab, "synsets")
    lookup = {s: i for i, s in enumerate(vocab)}
    orig = np.array([lookup[s] for s in syn], dtype=np.int16)
    require(len(orig) == N and (np.bincount(orig) == 50).all(), "original labels")
    named = read_named(raw)
    oracle = np.load(raw / "oracle.npy", allow_pickle=False)
    values = np.load(raw / "predictions.npy", allow_pickle=False)
    require(
        oracle.shape == (N, 1)
        and oracle.dtype.kind == "i"
        and oracle.min() == 1
        and oracle.max() == 1000,
        "oracle",
    )
    require(
        values.shape == (N, 102)
        and values.dtype.kind == "i"
        and values.min() == 0
        and values.max() == 1000,
        "predictions",
    )
    sorted_rows = np.argsort(orig, kind="stable")
    order = np.arange(N) if np.array_equal(orig + 1, oracle[:, 0]) else sorted_rows
    require(np.array_equal(orig[order] + 1, oracle[:, 0]), "no matching order")
    models = np.empty(values.shape, dtype=np.int16)
    models[order] = values - 1
    data = {
        "source_sha256": digests,
        "order": "filename" if order is not sorted_rows else "class_then_filename",
        "gate": agreement(orig, models, named, sorted_rows),
        "encoding": compare_code(raw, orig, models, named),
    }
    panels = {"named": named}
    if data["gate"]["passed"]:
        shifted = models.copy()
        shifted[:, 58] += 1
        panels.update(literal=models, shifted=shifted, omitted=np.delete(models, 58, axis=1))
    return orig, panels, data
