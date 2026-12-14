"""Byte-locked audit of three external releases, with no model execution."""

import argparse
import hashlib
import io
import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
from sources import acquire, require, result


def numeric(path):
    if path.suffix == ".npy":
        arr = np.load(path, allow_pickle=False)
    else:
        arr = np.loadtxt(path, delimiter=",", ndmin=2)
    require(np.array_equal(arr, arr.astype(np.int64)), "non-integral value")
    return arr


def digest(a):
    return hashlib.sha256(np.asarray(a, dtype="<i8").tobytes("C")).hexdigest()


def describe(a):
    return {
        "shape": list(a.shape),
        "range": [int(a.min()), int(a.max())],
        "ordered_int64_sha256": digest(a),
    }


def compare(raw):
    files = {**acquire(raw), **acquire(raw, "shape")}
    a, b = (numeric(raw / f"{prefix}predictions.npy") for prefix in ("", "selector_"))
    y, z = (numeric(raw / f"{prefix}oracle.npy") for prefix in ("", "selector_"))
    require(a.shape == b.shape == (50000, 102) and y.shape == z.shape == (50000, 1), "shape")
    corrected = a.copy()
    corrected[:, 58] += 1
    stream = io.BytesIO()
    np.save(stream, corrected, allow_pickle=False)
    different = np.count_nonzero(a != b, axis=0)
    variants = {}
    for name, table in [("original", a), ("second_release", b)]:
        hits = (table == y).sum(axis=0)
        variants[name] = {
            **describe(table),
            "column59_hits": int(hits[58]),
            "rank": 1 + int((hits > hits[58]).sum()),
            "ties_including_self": int((hits == hits[58]).sum()),
        }
    selector = {
        **variants,
        "same_reference": np.array_equal(y, z),
        "changed_cells": int(different.sum()),
        "changed_columns_one_based": (np.flatnonzero(different) + 1).tolist(),
        "matches_after_shift": int(np.count_nonzero(corrected == b)),
        "shifted_file_sha256": hashlib.sha256(stream.getvalue()).hexdigest(),
        "shifted_npy_exact": stream.getvalue() == (raw / "selector_predictions.npy").read_bytes(),
    }

    table, labels, classes = (
        numeric(raw / ("picker_" + x + ".csv")) for x in ("predictions", "oracle", "labelspace")
    )
    outside = ~np.isin(table, classes)
    controls = {}
    for name in ("5592", "4070"):
        control = numeric(raw / ("cifar" + name + "_predictions.npy"))
        require(table.shape == control.shape, "incompatible control shape")
        match = table == control
        controls[name] = {
            **describe(control),
            "same_cells": int(match.sum()),
            "same_columns": int(match.all(axis=0).sum()),
            "same_rows": int(match.all(axis=1).sum()),
        }
    picker = {
        "predictions": describe(table),
        "reference": describe(labels),
        "classes": describe(classes),
        "reference_matches_ds3": np.array_equal(labels.ravel(), y.ravel()),
        "overview_lines": len((raw / "picker_overview.csv").read_text().splitlines()),
        "overview_matches_ds3": files["overview.csv"] == files["picker_overview.csv"],
        "outside_cells": int(outside.sum()),
        "outside_rows": int(outside.any(axis=1).sum()),
        "outside_values": np.unique(table[outside]).astype(int).tolist(),
        "cifar": controls,
    }
    return {"sha256": files, "selector": selector, "picker": picker}


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--raw", type=Path, required=True)
    parser.add_argument("--create", action="store_true")
    args = parser.parse_args()
    result("comparison", compare(args.raw), args.create)
