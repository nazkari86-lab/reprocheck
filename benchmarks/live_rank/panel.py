"""Pin the exact question intersection, binary scores, and two published curation masks."""

import argparse
import csv
import hashlib
import json
import sys
from pathlib import Path

from sources import HERE, CAT, collect, require

sys.path.insert(0, str(HERE.parents[1] / "src"))
from reprocheck.batch_order import Panel  # noqa: E402
from reprocheck.public_review import encode  # noqa: E402

COHORTS = ("initial", "later")
POLICIES = ("unchanged", "present")


def save(name, result, create):
    path = HERE / (name + ".json")
    data = encode(result)
    if create and not path.exists():
        with path.open("xb") as f:
            f.write(data)
    require(data == path.read_bytes(), "mismatch " + name)
    print("MATCH", name, hashlib.sha256(data).hexdigest(), flush=True)


def mask(values):
    return sum(1 << i for i, v in enumerate(values) if v)


def extract(raw):
    import pyarrow.parquet as pq

    collect(raw, False)
    full, clean = [pq.read_table(raw / (f + ".parquet")).to_pylist() for f in ("gsm8k", "platinum")]
    orig = {r["question"]: i for i, r in enumerate(full)}
    status = {orig[r["question"]]: r["cleaning_status"] for r in clean}
    require(len(full) == len(orig) == 1319 and len(clean) == len(status) == 1209, "question set")
    require(set(status.values()) == {"consensus", "verified", "revised"}, "review status")
    changed = {
        orig[r["question"]] for r in clean if r["answer"] != full[orig[r["question"]]]["answer"]
    }
    require(
        changed == {i for i in status if status[i] == "revised"} and len(changed) == 10,
        "revised labels",
    )
    runs = {g: [] for g in COHORTS}
    for i, (v, key, *_) in enumerate(CAT["runs"]):
        items, preds = [
            json.loads((raw / f"{i:02}-{name}.json").read_bytes())
            for name in ("instances", "display_predictions")
        ]
        mapping = {item["id"]: orig[item["input"]["text"]] for item in items}
        require(
            all(
                t["split"] == "test" and t["id"] == "id" + str(7473 + mapping[t["id"]])
                for t in items
            ),
            "identity",
        )
        require(len(mapping) == len(items) == len(set(mapping.values())), "duplicate item")
        values = {}
        for row in preds:
            j = mapping[row["instance_id"]]
            x = row["stats"].get("final_number_exact_match")
            require(
                j not in values and row["train_trial_index"] == 0 and x in (0, 1),
                "repeated or incomplete prediction",
            )
            values[j] = int(x)
        require(len(values) == len(mapping), "absent predictions")
        runs[COHORTS[int(v > 0)]].append((key[10:].split(",")[0], values))
    result = {}
    for group, rows in runs.items():
        ids = sorted(set.intersection(*(set(vals) for _, vals in rows)))
        require(ids and len({m for m, _ in rows}) == len(rows), "intersection")
        result[group] = {
            "ids": ids,
            "models": [m for m, _ in rows],
            "run_sizes": [len(vals) for m, vals in rows],
            "columns": [hex(mask(vals[j] for j in ids)) for _, vals in rows],
            "unchanged": hex(mask(j not in status or j in changed for j in ids)),
            "present": hex(mask(j not in status for j in ids)),
        }
        print(group, len(rows), len(ids), [int(result[group][q], 16).bit_count() for q in POLICIES])
    return result


def load(group, policy):
    f = json.loads((HERE / "fixtures.json").read_bytes())[group]
    flags = int(f[policy], 16)
    ids = f["ids"]
    b = sorted({i // 25 for i in ids})
    batches = [mask(j // 25 == v for j in ids) for v in b]
    cols = [int(s, 16) for s in f["columns"]]
    require(len(set(ids)) == len(ids) and max(cols + [flags]) < 1 << len(ids), "shape")
    return Panel(cols, batches, [(flags & m).bit_count() for m in batches]), ids, flags, f["models"]


def export(dest):
    dest.mkdir(parents=True, exist_ok=False)
    for group in COHORTS:
        panel, ids, flags, models = load(group, "unchanged")
        with (dest / (group + ".csv")).open("x", newline="") as f:
            out = csv.writer(f, lineterminator="\n")
            out.writerow(["item_id", "batch", *models])
            for i, j in enumerate(ids):
                out.writerow([j, f"g{j // 25:02}", *((bit >> i) & 1 for bit in panel.columns)])
        with (dest / (group + "-labels.csv")).open("x", newline="") as f:
            out = csv.writer(f, lineterminator="\n")
            out.writerow(["item_id", "exclude"])
            for i, j in enumerate(ids):
                out.writerow([j, (flags >> i) & 1])


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--raw", type=Path)
    ap.add_argument("--create", action="store_true")
    ap.add_argument("--export", type=Path)
    opt = ap.parse_args()
    if opt.raw:
        save("fixtures", extract(opt.raw), opt.create)
    if opt.export:
        export(opt.export)
