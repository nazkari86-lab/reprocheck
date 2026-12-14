"""Read a finite key-set certificate using only public files and Python 3.11+."""

import argparse
import hashlib
import json
from math import prod
from pathlib import Path


def check(condition, reason):
    if not condition:
        raise ValueError(reason)


def sha(data):
    return hashlib.sha256(data).hexdigest()


def unique(rows):
    result = dict(rows)
    check(len(result) == len(rows), "duplicate JSON field")
    return result


def groups(hits, k):
    floor = sorted(hits, reverse=True)[k - 1]
    return [
        [i for i, v in enumerate(hits) if v == s]
        for s in sorted(set(hits), reverse=True)
        if s >= floor
    ]


def fields(panel, doc):
    check(isinstance(panel, dict) and set(panel) == {"rows", "models", "classes", "fixed"}, "panel")
    m = panel["models"]
    fixed = panel["fixed"]
    c = panel["classes"]
    check(type(c) is int and 2 <= c <= 64 and type(m) is list and 2 <= len(m) <= 128, "dimensions")

    def name(x):
        return type(x) is str and 0 < len(x) <= 256 and x.strip() == x

    check(all(name(x) for x in m) and len(set(m)) == len(m), "model names")
    check(
        type(fixed) is list
        and len(fixed) == len(m)
        and all(type(v) is int and 0 <= v <= 10**9 for v in fixed),
        "fixed",
    )
    check(type(panel["rows"]) is list and 0 < len(panel["rows"]) <= 1000, "edits")
    rows = {}
    for entry in panel["rows"]:
        check(type(entry) is list and len(entry) == 3, "row")
        i, old, pred = entry
        check(name(i) and i not in rows and type(old) is int and 0 <= old < c, "item")
        check(
            type(pred) is list
            and len(pred) == len(m)
            and all(type(v) is int and -1 <= v < c for v in pred),
            "responses",
        )
        rows[i] = (old, pred)
    check(type(doc) is dict and set(doc) == {"blocks"} and type(doc["blocks"]) is list, "options")
    total = 0
    seen = set()
    for b in doc["blocks"]:
        check(type(b) is dict and set(b) == {"items", "options"}, "block fields")
        ids = b["items"]
        opts = b["options"]
        check(
            type(ids) is list
            and len(ids) > 0
            and all(name(i) and i in rows and i not in seen for i in ids)
            and len(set(ids)) == len(ids),
            "partition",
        )
        seen.update(ids)
        check(type(opts) is list and 1 <= len(opts) <= 1024, "options")
        total += len(opts) * len(ids)
        check(total <= 100000, "oversized")
        for alt in opts:
            check(
                type(alt) is list
                and len(alt) == len(ids)
                and all(
                    type(v) is int and 0 <= v < c and v != rows[i][0]
                    for i, v in zip(ids, alt, strict=True)
                ),
                "classes",
            )
        check(len(set(map(tuple, opts))) == len(opts), "duplicates")
    check(seen == set(rows), "missing item")
    return rows


def analyze(blocks, reference=None):
    worlds = prod(len(b["options"]) for b in blocks)
    fixed = []
    answers = []
    for b in blocks:
        ids = b["items"]
        opts = b["options"]
        choices = [sorted(set(col)) for col in zip(*opts, strict=True)]
        if reference is not None:
            check([reference[i] for i in ids] in opts, "reference not covered")
        for j, values in enumerate(choices):
            if len(values) == 1:
                fixed.append(ids[j])
                continue
            for value in values:
                remain = [a for a in opts if a[j] == value]
                determined = [
                    ids[k]
                    for k, column in enumerate(zip(*remain, strict=True))
                    if k != j and len(choices[k]) > 1 and len(set(column)) == 1
                ]
                answers.append(
                    {
                        "id": ids[j],
                        "class": value,
                        "others": len(determined),
                        "remaining": str(worlds // len(opts) * len(remain)),
                    }
                )

    def largest(data):
        return max(data, key=lambda x: (x["others"], -int(x["remaining"])), default=None)

    output = {"fixed": sorted(fixed), "worlds": str(worlds), "worst": largest(answers)}
    if reference is not None:
        output["observed"] = largest([a for a in answers if reference[a["id"]] == a["class"]])
    return output


def validate(panel, doc, k):
    rows = fields(panel, doc)
    fixed = panel["fixed"]
    m = len(fixed)
    check(type(k) is int and 1 <= k <= m, "cutoff")
    parts = []
    for b in doc["blocks"]:
        contributions = []
        for alt in b["options"]:
            pairs = list(zip(b["items"], alt, strict=True))
            contributions.append([sum(rows[i][1][j] == v for i, v in pairs) for j in range(m)])
        parts.append(contributions)
    sample = [a + sum(g[0][j] for g in parts) for j, a in enumerate(fixed)]
    order = groups(sample, k)
    # Directly check prefix members against every lower- or same-scoring model.
    comparisons = 0
    for g in order:
        for a in g:
            for b in range(m):
                if b == a or sample[a] < sample[b]:
                    continue
                minimum = (
                    fixed[a]
                    - fixed[b]
                    + sum(min(option[a] - option[b] for option in part) for part in parts)
                )
                check(minimum >= int(sample[a] > sample[b]), "rank is not guaranteed")
                comparisons += 1
    return {"order": order, "checked": comparisons, **analyze(doc["blocks"])}


def read(panel_file, options_file, k, pin):
    a, b = panel_file.read_bytes(), options_file.read_bytes()
    binding = {"panel": sha(a), "options": sha(b), "top": k}
    stamp = sha((json.dumps(binding, sort_keys=True, separators=(",", ":")) + "\n").encode())
    check(pin is None or stamp == pin, "digest mismatch")
    panel, doc = [json.loads(x.decode(), object_pairs_hook=unique) for x in [a, b]]
    result = validate(panel, doc, k)
    result["order"] = [[panel["models"][j] for j in g] for g in result["order"]]
    return {"sha256": stamp, "pin_checked": pin is not None, **result}


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--panel", type=Path, required=True)
    ap.add_argument("--options", type=Path, required=True)
    ap.add_argument("--top", type=int, default=5)
    ap.add_argument("--sha256")
    opt = ap.parse_args()
    try:
        print(json.dumps(read(opt.panel, opt.options, opt.top, opt.sha256), indent=2))
    except (OSError, ValueError, RecursionError) as e:
        raise SystemExit("REJECT " + str(e)) from e
