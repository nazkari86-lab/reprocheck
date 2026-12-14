"""Post-hoc source alignment and sensitivity to a declared alternative scoring policy."""

import argparse
import json
import re
import subprocess
from collections import Counter, defaultdict
from fractions import Fraction
from itertools import combinations
from pathlib import Path

import pyarrow.parquet as pq
from fetch import ROOT, SOURCES, digest
from scipy.stats import binomtest

from reprocheck.paired import Margins

INTEGER = re.compile(r"(?:0|[1-9][0-9]*|[1-9][0-9]{0,2}(?:,[0-9]{3})+)")


def grouped_equivalent(a, b):
    return (
        isinstance(a, str)
        and isinstance(b, str)
        and a != b
        and INTEGER.fullmatch(a) is not None
        and INTEGER.fullmatch(b) is not None
        and a.replace(",", "") == b.replace(",", "")
    )


def source(directory, task, spec, fetch):
    path = directory / (task + ".parquet")
    if fetch and not path.exists():
        directory.mkdir(parents=True, exist_ok=True)
        temp = path.with_suffix(".part")
        subprocess.run(
            [
                "curl",
                "-fsSL",
                "--max-time",
                "120",
                "--max-filesize",
                "180000000",
                spec["source"].format(task=task),
                "-o",
                str(temp),
            ],
            check=True,
        )
        if digest(temp) != spec["sha256"][task]:
            raise ValueError(f"Unexpected {task} raw digest")
        temp.replace(path)
    if digest(path) != spec["sha256"][task]:
        raise ValueError(f"Changed {task} raw release")
    fields = ["item_id", "model_id", "subset", "paper_status", "label", "cleaned_response", "score"]
    if task == "gsm8k":
        fields.append("full_label")
    return pq.read_table(path, columns=fields).to_pylist()


def measure(x, y):
    a, b = sum(x), sum(y)
    overlap = sum(u * v for u, v in zip(x, y, strict=True))
    disc = a + b - 2 * overlap
    ref = binomtest(a - overlap, disc).pvalue if disc else 1.0
    m = Margins(len(x), a, b)
    threshold = m.threshold(Fraction(1, 20))
    reject = overlap >= threshold
    assert reject == (ref <= 0.05)
    return {
        "gap": a - b,
        "p": float(ref),
        "reject": reject,
        "minimum": m.minimum(threshold, reject)[1],
    }


def effects(matrix, keys, matches):
    base = {m: list(map(int, col)) for m, col in matrix.items() if None not in col}
    alt = {m: col.copy() for m, col in base.items()}
    for row in matches:
        if row["model"] in alt:
            alt[row["model"]][keys.index(row["item"])] = 1
    outcomes = []
    changed = Counter({"decision": 0, "direction": 0, "minimum": 0})
    for a, b in combinations(sorted(base), 2):
        old, new = [measure(data[a], data[b]) for data in (base, alt)]
        diff = []
        if old["reject"] != new["reject"]:
            diff.append("decision")

        def sign(x):
            return (x > 0) - (x < 0)

        if sign(old["gap"]) != sign(new["gap"]):
            diff.append("direction")
        if old["minimum"] != new["minimum"]:
            diff.append("minimum")
        changed.update(diff)
        if diff:
            outcomes.append(
                {"models": [a, b], "original": old, "alternative": new, "changed": diff}
            )
    return {
        "complete_pairs": len(base) * (len(base) - 1) // 2,
        "changes": dict(changed),
        "cases": outcomes,
    }


def same_answer(records):
    """Exploratory control using all identical non-null parsed responses per item."""
    groups = defaultdict(list)
    for row in records:
        if row["cleaned_response"] is not None:
            groups[(row["item_id"], row["cleaned_response"])].append(row)
    conflicts = []
    for (item, answer), rows in sorted(groups.items()):
        if len({r["score"] for r in rows}) <= 1:
            continue
        assert {r["score"] for r in rows} == {0, 1}
        assert len({r["full_label"] for r in rows}) == 1
        by_score = []
        for score in (0, 1):
            block = [r for r in rows if r["score"] == score]
            labels = {r["label"] for r in block}
            assert len(labels) == 1
            by_score.append({"label": labels.pop(), "models": sorted(r["model_id"] for r in block)})
        assert grouped_equivalent(by_score[0]["label"], answer) and by_score[1]["label"] == answer
        conflicts.append({"item": item, "answer": answer, "zero": by_score[0], "one": by_score[1]})
    return conflicts


def audit(task, records, unscored):
    name = f"scores/{task}.parquet"
    if digest(SOURCES / name) != json.loads((ROOT / "sources.lock.json").read_text())[name]:
        raise ValueError("Score matrix changed")
    matrix = pq.read_table(SOURCES / name).to_pydict()
    keys = matrix.pop("item_key")
    index = {}
    labels, full_labels = defaultdict(set), defaultdict(set)
    matches = []
    for row in records:
        assert row["subset"] is None and row["paper_status"] == "included"
        key = "::" + row["item_id"]
        model = row["model_id"]
        assert (model, key) not in index
        index[model, key] = row["score"]
        labels[key].add(row["label"])
        full_labels[key].add(row.get("full_label"))
        if (
            task == "gsm8k"
            and row["score"] == 0
            and grouped_equivalent(row["label"], row["cleaned_response"])
        ):
            matches.append(
                {
                    "item": key,
                    "model": model,
                    "label": row["label"],
                    "cleaned_response": row["cleaned_response"],
                    "score": 0,
                }
            )
    variants = [x for x in labels.values() if len(x) > 1]
    assert all(len(v) == 2 and grouped_equivalent(*v) for v in variants)
    assert all(len(v) == 1 for v in full_labels.values())
    missing = defaultdict(Counter)
    assert len(set(keys)) == len(keys)
    matched = 0
    for model, col in matrix.items():
        for key, score in zip(keys, col, strict=True):
            assert index.get((model, key)) == score
            present = (model, key) in index
            matched += present
            if score is None:
                missing[model]["score_null" if present else "no_record"] += 1
    assert matched == len(records)
    causes = Counter()
    models = Counter()
    for a, b, *_, decision, reject in unscored[task]:
        if decision == "undetermined" and reject:
            incomplete = [m for m in (a, b) if m in missing]
            models.update(incomplete)
            causes["+".join(sorted(set().union(*(missing[m] for m in incomplete))))] += 1
    output = {
        "aligned_records": matched,
        "items": len(keys),
        "models": len(matrix),
        "label_format_variants": len(variants),
        "missing": dict(missing),
        "deletion_sensitive": dict(causes),
        "affected_columns": dict(models),
    }
    if task == "gsm8k":
        output.update(
            same_answer=same_answer(records),
            equivalent_zeros=matches,
            model_count=len({r["model"] for r in matches}),
            item_count=len({r["item"] for r in matches}),
            effects=effects(matrix, keys, matches),
        )
    return output


def run(directory, fetch):
    assert grouped_equivalent("1,000", "1000") and grouped_equivalent("1234567", "1,234,567")
    assert not any(
        grouped_equivalent(v, "1000")
        for v in ("1,00,0", "1000", " 1,000", "1,000.", "01,000", "１,000", None, 1000, "1,000\n")
    )
    spec = json.loads((ROOT / "format_check.json").read_text())
    unscored = json.loads((ROOT / "results/unscored.json").read_text())
    affected = {
        name
        for name, rows in unscored.items()
        if any(r[-1] and r[-2] == "undetermined" for r in rows)
    }
    assert affected == set(spec["sha256"])
    return {
        task: audit(task, source(directory, task, spec, fetch), unscored)
        for task in sorted(affected)
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--raw", required=True, type=Path)
    parser.add_argument("--fetch", action="store_true")
    parser.add_argument("--output", required=True, type=Path)
    args = parser.parse_args()
    results = run(args.raw, args.fetch)
    for task, stats in results.items():
        print(task, stats["aligned_records"], stats["deletion_sensitive"])
    x = results["gsm8k"]
    print("matches", len(x["equivalent_zeros"]), x["item_count"], x["model_count"])
    print("pairs", x["effects"]["complete_pairs"], x["effects"]["changes"])
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(results, indent=2, sort_keys=True, allow_nan=False) + "\n")
