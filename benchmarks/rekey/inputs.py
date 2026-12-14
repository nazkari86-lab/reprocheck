"""Regrade changed keys in the pinned HELM Lite and MMLU releases."""

import argparse
import hashlib
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
GSM = ROOT.parent / "live_rank"
MMLU = ROOT.parent / "key_audit"
sys.path[:0] = [str(ROOT.parents[1] / "src"), str(GSM), str(MMLU)]
from reprocheck.public_review import encode, indices, require  # noqa: E402
from reprocheck.repair_order import Repair  # noqa: E402


def save(name, payload, create):
    data = encode(payload)
    target = ROOT / f"{name}.json"
    if create and not target.exists():
        with target.open("xb") as f:
            f.write(data)
    require(data == target.read_bytes(), name + " mismatch")
    print("MATCH", name, hashlib.sha256(data).hexdigest(), flush=True)


def pack(ids, names, old, new, drops, edits):
    def bits(values):
        return hex(sum(1 << i for i, value in enumerate(values) if value))

    require(
        len(old) == len(new) == len(names) == len(set(names))
        and len(ids) == len(set(ids)) == len(drops) == len(edits)
        and all(len(c) == len(ids) for c in old + new),
        "invalid shape",
    )
    flags = [int(k) for k in edits]
    require(not any(e and d for e, d in zip(flags, drops, strict=True)), "overlap")
    result = {
        "ids": ids,
        "models": names,
        "dropped": bits(drops),
        "replaced": bits(flags),
        "columns": [bits(c) for c in old],
        "new_hits": [bits(v and e for v, e in zip(c, flags, strict=True)) for c in new],
    }
    unpack(result)
    return result


def unpack(f):
    n = len(f["ids"])
    cols, revised = [[int(x, 16) for x in f[key]] for key in ("columns", "new_hits")]
    drops, edits = [int(f[k], 16) for k in ("dropped", "replaced")]
    require(max(cols + revised + [drops, edits]) < 1 << n, "bit outside input")
    p = Repair.build(cols, drops, edits)
    require(
        all(not c & ~u for c, u in zip(revised, p.uncertain, strict=True)), "invalid revised hits"
    )
    truth = {(i, j): (revised[j] >> i) & 1 for j, u in enumerate(p.uncertain) for i in indices(u)}
    return p, truth


def final(text, proposed):
    # HELM evaluate_reference_metrics.get_final_number and the proposed
    # sensitivity in stanford-crfm/helm#4337. The historic dot is a wildcard.
    pattern = r"-?\d[\d,]*(?:\.\d+)?" if proposed else r"-?[\d,]+(?:.\d+)?"
    matches = re.findall(pattern, text)
    return matches[-1].replace(",", "").strip() if matches else ""


def gsm(raw):
    import pyarrow.parquet as pq
    import panel

    locked = json.loads((GSM / "fixtures.json").read_bytes())
    require(locked == panel.extract(raw), "panel changed")
    orig, clean = [
        pq.read_table(raw / f"{stem}.parquet").to_pylist() for stem in ("gsm8k", "platinum")
    ]
    by_text = {r["question"]: r for r in clean}

    def answer(r):
        s = r["answer"].split("####")[-1].strip()
        require(re.fullmatch(r"-?[\d,]+(?:\.\d+)?", s) is not None, "nonnumeric key")
        return s.replace(",", "")

    for r in clean:
        answer(r)
    result = {}
    run = 0
    for name in panel.COHORTS:
        fixture = locked[name]
        ids = fixture["ids"]
        before = [answer(orig[i]) for i in ids]
        after = [
            answer(by_text[orig[i]["question"]]) if orig[i]["question"] in by_text else None
            for i in ids
        ]
        drops = [x is None for x in after]
        edits = [x is not None and x != y for x, y in zip(after, before, strict=True)]
        old = [[], []]
        new = [[], []]
        flips = [0, 0]
        for _ in fixture["models"]:
            items, rows = [
                json.loads((raw / f"{run:02}-{tag}.json").read_bytes())
                for tag in ("instances", "display_predictions")
            ]
            run += 1
            refs = {}
            for item in items:
                (ref,) = [r["output"]["text"] for r in item["references"] if "correct" in r["tags"]]
                refs[int(item["id"][2:]) - 7473] = ref
            preds = {int(r["instance_id"][2:]) - 7473: r for r in rows}
            for rule in (0, 1):
                require([final(refs[i], rule) for i in ids] == before, "reference mismatch")
                tokens = [final(preds[i]["predicted_text"], rule) for i in ids]
                old[rule].append([a == b for a, b in zip(tokens, before, strict=True)])
                new[rule].append([a == b for a, b in zip(tokens, after, strict=True)])
            require(
                old[0][-1] == [preds[i]["stats"]["final_number_exact_match"] for i in ids],
                "historical replay",
            )
            for a, b in zip(old[0][-1], old[1][-1], strict=True):
                if a != b:
                    flips[int(b)] += 1
        for rule, suffix in enumerate(["", "-regex"]):
            f = pack(ids, fixture["models"], old[rule], new[rule], drops, edits)
            require(rule or f["columns"] == fixture["columns"], "historical matrix")
            require(f["dropped"] == fixture["present"], "deletions")
            f["revised_same_key"] = (
                int(fixture["unchanged"], 16) & ~int(f["replaced"], 16) & ~int(f["dropped"], 16)
            ).bit_count()
            f["regex_flips_down_up"] = flips
            result[name + suffix] = f
        print(
            name,
            len(ids) * len(fixture["models"]),
            "historical exact, flips down/up",
            flips,
            "changed",
            [i for i, v in zip(ids, edits, strict=True) if v],
            flush=True,
        )
    require(run == 94, "incomplete cohort")
    return result


def mmlu(raw):
    import acquire
    import evaluate
    import screen

    acquire.verify(raw)
    keys, index, scores, decoded, answers, stats = screen.collect(raw)
    lock = json.loads(screen.ORDER.read_bytes())
    require(stats["mismatched_scores"] == 0 and stats["runs"] == lock["runs"], "original grades")
    for name, values in (("index", index), ("item", keys)):
        require(screen.fingerprint(values) == lock[name + "_sha256"], name)
    for name, arr in (("score", scores), ("decoded", decoded)):
        require(hashlib.sha256(arr.tobytes()).hexdigest() == lock[name + "_sha256"], name)
    _, wrong, _, primary, sensitivity, _ = evaluate.annotations(raw, index, answers)
    cols = [i for i, (_, name, _) in enumerate(acquire.MODELS) if name in lock["targets"]]
    names = [acquire.MODELS[i][1] for i in cols]
    require(names == lock["targets"] and len(cols) == 42, "MMLU cohort")
    results = {}
    for name, choices in (("redux", primary), ("redux-float", sensitivity)):
        edits = [bool(b and len(ch) == 1) for b, ch in zip(wrong, choices, strict=True)]
        drops = [bool(b and not e) for b, e in zip(wrong, edits, strict=True)]
        after = [ch[0] for ch in choices]
        require(
            all(not e or a != b for e, a, b in zip(edits, answers, after, strict=True)),
            "unchanged key",
        )
        f = pack(
            list(range(len(keys))),
            names,
            scores[:, cols].T.tolist(),
            [(decoded[:, j] == after).tolist() for j in cols],
            drops,
            edits,
        )
        print(name, len(keys), "rows, dropped", sum(drops), "changed", sum(edits), flush=True)
        results[name] = f
    return results


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--gsm", type=Path, required=True)
    ap.add_argument("--mmlu", type=Path, required=True)
    ap.add_argument("--create", action="store_true")
    opts = ap.parse_args()
    save("fixtures", gsm(opts.gsm) | mmlu(opts.mmlu), opts.create)
