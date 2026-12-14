"""Independent three-file reproduction using Python's standard library only."""

import argparse
import csv
import json
import sys
from array import array
from decimal import Decimal
from math import comb
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from fetch import RESULTS, acquire, require


def matrix(path, columns):
    # Only the two byte-pinned, uncompressed little-endian int64 matrices.
    # Do not parse or evaluate any Python expression in a generic NPY file.
    header = "{'descr': '<i8', 'fortran_order': False, 'shape': (50000, " + str(columns) + "), }"
    values = array("q")
    with path.open("rb") as f:
        require(
            f.read(10) == b"\x93NUMPY\x01\x00v\x00"
            and f.read(118).strip() == header.encode()
            and values.itemsize == 8,
            "NPY layout",
        )
        values.fromfile(f, 50000 * columns)
        require(not f.read(1), "unexpected trailer")
    if sys.byteorder != "little":
        values.byteswap()
    return values


def sign(a, b, tests):
    # Sum the exact binomial tail backwards from its largest term. The
    # remaining terms are bounded by a geometric series with decreasing ratio.
    n = a + b
    i = min(a, b)
    numerator = comb(n, i) * 40 * tests
    denominator = 1 << n
    while numerator <= denominator:
        if numerator * (n - i + 1) <= denominator * (n - 2 * i + 1):
            return 1 if a > b else -1
        denominator -= numerator
        numerator = numerator * i // (n - i + 1)
        i -= 1
    return 0


def verify(raw, fetch=False, export=None):
    files = {"oracle.npy", "predictions.npy", "overview.csv"}
    digests = acquire(raw, fetch=fetch, only=files)
    reference = matrix(raw / "oracle.npy", 1)
    values = matrix(raw / "predictions.npy", 102)
    rows = [r.rsplit(",", 1) for r in (raw / "overview.csv").read_text().splitlines()]
    require(len(rows) == 102 and set(reference) == set(range(1, 1001)), "reference")
    vocab = set(reference)
    other = set(range(1000))
    unusual = []
    scores = []
    for i, (_, acc) in enumerate(rows):
        column = values[i::102]
        codes = set(column)
        require(codes in (vocab, other), "unrecognized class dictionary")
        if codes == other:
            unusual.append(i)
        correct = bytes(x == y for x, y in zip(column, reference, strict=True))
        require(correct.count(1) == Decimal(acc) * 50000, "overview")
        scores.append(correct)
    require(len(unusual) == 1, "expected one range conflict")
    j = unusual[0]
    old = scores[j]
    shifted = bytes(x + 1 == y for x, y in zip(values[j::102], reference, strict=True))
    hits = [old.count(1), shifted.count(1)]
    ranks = [1 + sum(peer.count(1) > n for i, peer in enumerate(scores) if i != j) for n in hits]
    print("COLUMN", j + 1, rows[j][0], "HITS", hits, "RANK", ranks)
    results = {}
    tables = []
    for family in (1, 5151, 10302):
        rev, changed = [], []
        for i, peer in enumerate(scores):
            if i == j:
                continue

            def evaluate(candidate):
                n11 = sum(x * y for x, y in zip(peer, candidate, strict=True))
                a, b = candidate.count(1) - n11, peer.count(1) - n11
                return [a, b, sign(a, b, family)]

            first = evaluate(old)
            second = evaluate(shifted)
            if family == 1:
                tables.append({"peer": i, "literal": first, "alternative": second})
            if first[2] * second[2] == -1:
                rev.append(i)
            if bool(first[2]) != bool(second[2]):
                changed.append(i)
        results[str(family)] = {"reversed": rev, "rejection_changed": changed}
        print("FAMILY", family, "REVERSALS", len(rev), "REJECTION CHANGES", len(changed))
    # Read the expected values only after the independent computation.
    expected = json.loads((RESULTS / "diagnostic.json").read_bytes())
    expected_correction = json.loads((RESULTS / "correction.json").read_bytes())
    (item,) = expected["audit"]["candidates"]
    require(
        digests == expected["inputs"]
        and j == item["index"]
        and item["offset"] == 1
        and hits == item["hits"]
        and ranks == item["rank"]
        and item["comparisons"] == tables,
        "direct mismatch",
    )
    require(
        all(result == expected_correction[name]["original"] for name, result in results.items()),
        "multiplicity mismatch",
    )
    if export:
        with export.open("x", encoding="utf-8", newline="") as f:
            writer = csv.writer(f, lineterminator="\n")
            writer.writerow(["item_id", "reference"] + [f"M{i + 1:03}" for i in range(102)])
            for i, y in enumerate(reference):
                writer.writerow([f"q{i + 1}", y, *values[102 * i : 102 * (i + 1)]])
    print("PASS 102 published scores and 303 paired comparisons from three files")


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--raw", type=Path, required=True)
    ap.add_argument("--fetch", action="store_true")
    ap.add_argument("--csv", type=Path)
    args = ap.parse_args()
    verify(args.raw, args.fetch, args.csv)
