"""Rebuild the jury tables from the archived endpoints and pinned prediction files."""

from __future__ import annotations

import argparse
import csv
import hashlib
import json
from collections import Counter
from itertools import combinations
from pathlib import Path
from tempfile import TemporaryDirectory

from reprocheck.audit import run_audit

HERE = Path(__file__).resolve().parent
TSML = HERE.parent / "external_tsml_eval"


def write(data, dest, check):
    if check:
        if dest.read_bytes() != data.encode():
            raise ValueError(f"Different result for {dest.name}")
    else:
        dest.write_bytes(data.encode())
    print(dest.name, hashlib.sha256(data.encode()).hexdigest())


def table(records):
    import io

    stream = io.StringIO()
    writer = csv.DictWriter(stream, fieldnames=list(records[0]), lineterminator="\n")
    writer.writeheader()
    writer.writerows(records)
    return stream.getvalue()


def pair_table():
    data = json.loads((HERE.parent / "linkage/results/endpoints.json").read_bytes())
    bounds = dict(zip(map(tuple, data["pairs"]), data["bounds"], strict=True))
    records = []
    for i, j in combinations(range(102), 2):
        a, b = bounds[i, 107]
        c, d = bounds[j, 107]
        lo, hi = bounds[i, j]
        if not a - d <= lo <= hi <= b - c:
            raise ValueError("Non-nested intervals")

        def verdict(x, y):
            if x > 0:
                return "A"
            if y < 0:
                return "B"
            if x == y:
                return "tie"
            return "both" if x < 0 < y else "possible_tie"

        records.append(
            dict(
                column_A=i + 1,
                column_B=j + 1,
                separate_min=a - d,
                separate_max=b - c,
                shared_min=lo,
                shared_max=hi,
                separate=verdict(a - d, b - c),
                shared=verdict(lo, hi),
            )
        )
    for side in ["separate", "shared"]:
        print(side, Counter(r[side] for r in records))
    return records


def swaps(rows):
    # Group the exchanges by ordered (truth,prediction) cells. Every unordered
    # pair of distinct true labels is counted once, including neutral changes.
    result = Counter()
    for ((a, p), n), ((b, q), m) in combinations(Counter(rows).items(), 2):
        if a != b:
            result[int(a == q) + (b == p) - (a == p) - (b == q)] += m * n
    return result


def controls():
    plan = json.loads((HERE / "protocol.json").read_bytes())
    inputs = json.loads((TSML / "protocol.json").read_bytes())["inputs"]
    results, exchanges = [], []
    for meta in inputs:
        name = meta["path"]
        if "/classification/" not in name:
            continue
        data = (TSML / "sources" / name).read_bytes()
        if hashlib.sha1(f"blob {len(data)}\0".encode() + data).hexdigest() != meta["git_blob_sha1"]:
            raise ValueError(name)
        rows = [(row[0], row[1]) for row in csv.reader(data.decode().splitlines()[3:])]
        identifier = "/".join(Path(name).parts[k] for k in (-4, -2))
        counts = swaps(rows)
        exchanges.append(
            dict(
                run=identifier,
                rows=len(rows),
                exchanges=sum(counts.values()),
                minus2=counts[-2],
                minus1=counts[-1],
                unchanged=counts[0],
                plus1=counts[1],
                plus2=counts[2],
            )
        )
        with TemporaryDirectory() as folder:
            root = Path(folder)
            train, test, pred, report = (
                root / n for n in ("train.csv", "test.csv", "pred.csv", "paper.md")
            )
            train.write_text("id,label\ntrain,0\n")
            test.write_text("id,label\n" + "".join(f"{i},{a}\n" for i, (a, _) in enumerate(rows)))
            for case, expected in plan["cases"].items():
                submission = [[str(i), a, p] for i, (a, p) in enumerate(rows)]
                if case == "reverse_predictions":
                    submission.reverse()
                elif case == "swap_two_distinct_truths":
                    k = next(k for k, (a, _) in enumerate(rows) if a != rows[0][0])
                    submission[0][1], submission[k][1] = submission[k][1], submission[0][1]
                elif case == "duplicate_first_key":
                    submission[1][0] = submission[0][0]
                elif case == "remove_last":
                    submission.pop()
                offset = int(case == "without_keys")
                pred.write_text(
                    "id,y_true,y_pred\n"[3 * offset :]
                    + "".join(",".join(r[offset:]) + "\n" for r in submission)
                )
                hits = sum(a == p for _, a, p in submission)
                report.write_text(f"Accuracy: {hits / len(submission):.12f}\n")
                plain = run_audit(report_path=report, predictions_path=pred)
                checked = run_audit(
                    report_path=report,
                    predictions_path=pred,
                    train_path=train,
                    test_path=test,
                    label_column="label",
                )
                link = checked.parameters["prediction_alignment"]
                results.append(
                    dict(
                        run=identifier,
                        case=case,
                        expected=expected,
                        observed=link["status"],
                        hits=hits,
                        original_hits=sum(a == p for a, p in rows),
                        rows=len(submission),
                        arithmetic=plain.claims[0].status,
                        overall=checked.status,
                        claim=checked.claims[0].status,
                    )
                )
    if len(exchanges) != 13:
        raise ValueError("Wrong input set")
    print("controls", Counter(r["observed"] for r in results))
    print("arithmetic", Counter(r["arithmetic"] for r in results))
    print("swaps", sum(r["unchanged"] for r in exchanges), sum(r["exchanges"] for r in exchanges))
    print(
        "unchanged selected",
        sum(
            r["hits"] == r["original_hits"]
            for r in results
            if r["case"] == "swap_two_distinct_truths"
        ),
    )
    if any(r["expected"] != r["observed"] for r in results):
        raise ValueError("Unexpected alignment outcome")
    return results, exchanges


def numbering(raw):
    import numpy as np

    def read(name):
        return np.load(raw / (name + ".npy"), allow_pickle=False)

    ref = read("oracle")
    panel = read("predictions")
    selector = read("selector_predictions")
    if not np.array_equal(ref, read("selector_oracle")):
        raise ValueError("Different reference labels")
    codes = set(range(1, 1001))
    candidates = [j for j, v in enumerate(panel.T) if set(v) == set(range(1000))]
    if candidates != [58] or set(ref[:, 0]) != codes:
        raise ValueError("Unexpected class support")
    j = candidates[0]
    adjusted = panel.copy()
    adjusted[:, j] += 1
    if not np.array_equal(adjusted, selector):
        raise ValueError("Different predictions after translation")
    count = np.bincount(panel[:, j])
    print("numbering", panel.size, "rarest", count.argmin(), count.min())
    results = []
    for name, values in [("DS3Lab", panel), ("ModelSelector", selector)]:
        hits = (values == ref).sum(axis=0)
        for k, column in enumerate(values.T):
            results.append(
                dict(
                    panel=name,
                    column=k + 1,
                    rows=len(ref),
                    min_code=column.min(),
                    max_code=column.max(),
                    distinct=len(set(column)),
                    hits=hits[k],
                    rank=1 + int((hits > hits[k]).sum()),
                )
            )
        print(results[-102 + j])
    return results


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--raw", type=Path)
    parser.add_argument("--write", action="store_true", help="replace local derived tables")
    args = parser.parse_args()
    rows, changes = controls()
    for name, values in (("pairs", pair_table()), ("controls", rows), ("swaps", changes)):
        write(table(values), HERE / f"{name}.csv", not args.write)
    if args.raw:
        write(table(numbering(args.raw)), HERE / "numbering.csv", not args.write)
