"""Pinned panels. The displayed nominal match is never used to filter matchings."""

import argparse
import hashlib
import json
import sys
from itertools import combinations
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "reassessment"))
from alignment import aligned  # noqa: E402
from fetch import check_file, encode, require  # noqa: E402
from replay import labels  # noqa: E402

# 102 selector models, literal model 59, four named controls, never-correct reference.
LITERAL = 102
NAMED = range(103, 107)
ZERO = 107
PAIRS = [*combinations(range(103), 2), *combinations(NAMED, 2), *((i, ZERO) for i in range(ZERO))]


def options():
    ap = argparse.ArgumentParser()
    ap.add_argument("--raw", type=Path, required=True)
    ap.add_argument("--selector", type=Path, required=True)
    return ap


def panels(args):
    orig, groups, audit = aligned(args.raw)
    digest, real = labels(args.raw, False)
    hashes = audit["source_sha256"]
    hashes["real.json"] = digest
    sources = json.loads((HERE.parent / "codebook/lineage.json").read_bytes())["sources"]
    for name in ("selector_predictions.npy", "selector_oracle.npy"):
        hashes[name] = check_file(args.selector / name, sources[name])
    prediction = np.load(args.selector / "selector_predictions.npy", allow_pickle=False)
    ref = np.load(args.selector / "selector_oracle.npy", allow_pickle=False)
    order = np.argsort(orig, kind="stable")
    require(audit["order"] == "class_then_filename" and "shifted" in groups, "expected panel")
    require(
        np.array_equal(prediction - 1, groups["shifted"][order])
        and np.array_equal(ref.ravel() - 1, orig[order]),
        "intervention",
    )
    x = np.column_stack(
        (
            prediction - 1,
            groups["literal"][order, 58],
            groups["named"][order],
            np.full(len(order), -1),
        )
    ).astype(np.int16)
    y = real[order]
    require(y.any(axis=1).sum() == 46837 and not y[:, -1].any(), "reference")
    require(x.shape == (50000, 108) and np.all(np.bincount(orig) == 50), "shape")
    return x, y, hashes


def save(name, data, create):
    out = HERE / "results" / (name + ".json")
    blob = encode(data)
    if create and not out.exists():
        out.parent.mkdir(exist_ok=True)
        with out.open("xb") as f:
            f.write(blob)
    require(out.read_bytes() == blob, "mismatch in " + name)
    print("MATCH", name, hashlib.sha256(blob).hexdigest(), flush=True)
