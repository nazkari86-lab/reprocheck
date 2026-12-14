"""Reconstruct paired public tables from the 19 SHA-pinned upstream files."""

import hashlib
import json
from pathlib import Path

from reprocheck.batch_order import rank
from reprocheck.key_sets import Items
from reprocheck.public_review import require, encode

HERE = Path(__file__).resolve().parent
PLAN = json.loads((HERE / "protocol.json").read_bytes())
ORDER = "enc"


def records(folder, file):
    data = (folder / Path(file).name).read_bytes()
    require(hashlib.sha256(data).hexdigest() == PLAN["sources"][file], "upstream drift " + file)
    if file.endswith(".py"):
        return {}
    out = {}
    for line in data.splitlines():
        row = json.loads(line)
        require(row["uid"] not in out, "duplicate UID")
        out[row["uid"]] = row
    return out


def run(folder):
    raw = {Path(f).name: records(folder, f) for f in PLAN["sources"]}
    results = {}
    for corpus, name in [("SNLI", "snli"), ("MNLI", "mnli_m")]:
        votes = raw["chaosNLI_" + name + ".jsonl"]
        used = set()
        for split in ["dev", "test"]:
            tag = corpus + "_" + split
            keys = ["roberta-base_" + str(i) for i in range(3)]
            if corpus == "SNLI":
                keys = ["bert-base-uncased_0", "bert-base-uncased_1", *keys]
            runs = [raw[tag + "_" + run + ".json"] for run in keys]
            ids = set(runs[0])
            require(not used.intersection(ids), "overlap")
            require(all(ids == set(r) for r in runs), "run mismatch")
            used.update(ids)
            counts = {"all": len(ids), "joined": len(ids & votes.keys()), "no_majority": 0}
            rows, target = [], []
            old_hits = {v: [0] * len(keys) for v in "AB"}
            edited_hits = [0] * len(keys)
            for uid in sorted(ids):
                tup = [r[uid] for r in runs]
                require(len({x["true"] for x in tup}) == 1, "key drift")
                require(
                    all(
                        x["true"] in range(3)
                        and x["pred"] in range(3)
                        and x["probs"][x["pred"]] == max(x["probs"])
                        for x in tup
                    ),
                    "prediction",
                )
                old = [0, 2, 1][tup[0]["true"]]
                pred = [[0, 2, 1][x["pred"]] for x in tup]
                for j, v in enumerate(pred):
                    old_hits["A"][j] += int(v == old)
                    old_hits["B"][j] += int(v == old and uid in votes)
                if uid not in votes:
                    continue
                note = votes[uid]
                require(ORDER[old] == note["old_label"], "old key mismatch " + uid)
                hist = note["label_count"]
                require(
                    hist == [note["label_counter"].get(c, 0) for c in ORDER] and sum(hist) == 100,
                    "votes",
                )
                if max(hist) <= 50:
                    counts["no_majority"] += 1
                    continue
                new = hist.index(max(hist))
                if new == old:
                    continue
                rows.append([uid, old, pred])
                target.append(new)
                for j, v in enumerate(pred):
                    edited_hits[j] += int(v == old)
            table = {"classes": 3, "rows": rows, "models": keys}
            tables = {}
            for v in "AB":
                fixed = [a - b for a, b in zip(old_hits[v], edited_hits, strict=True)]
                updated = Items.parse(dict(table, fixed=fixed)).totals(target)
                tables[v] = dict(
                    old=old_hits[v],
                    fixed=fixed,
                    updated=updated,
                    order=rank(updated, len(keys)),
                    before=rank(old_hits[v], len(keys)),
                )
            results[tag] = dict(
                counts, edited=len(target), tables=tables, panel=table, reference=target
            )
        missing = set(votes) - used
        print(corpus, "unmatched annotations", len(missing))
        for split in ["dev", "test"]:
            results[corpus + "_" + split]["unmatched_in_corpus"] = len(missing)
    return results


if __name__ == "__main__":
    import argparse

    ap = argparse.ArgumentParser()
    ap.add_argument("folder", type=Path)
    ap.add_argument("output", type=Path)
    args = ap.parse_args()
    panels = run(args.folder)
    for k, x in panels.items():
        print(k, {j: v for j, v in x.items() if j not in ("panel", "reference")})
    args.output.write_bytes(encode(panels))
