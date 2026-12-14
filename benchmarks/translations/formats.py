"""Rescore the same generated strings with frozen, label-independent policies."""

import argparse
from functools import lru_cache
from itertools import combinations
import json
from pathlib import Path
import re

from fetch import HERE, KEYS, LANGS, MODELS, design, need, pin, raw_file
from study import study

SPEC = json.loads((HERE / "format_protocol.json").read_bytes())
POLICIES = ("published", "space", "boundary", "flex")
SUFFIX = r" \(?([ABCDEFGHIJ])\)?"
BOX = re.compile(r"\\boxed\{\s*([A-J])\s*\}")
FINAL = re.compile(r"(?:^|\n)[ \t]*(?:([A-J])|\(([A-J])\))\.?\s*\Z")


@lru_cache
def rules(lang):
    marker = SPEC["markers"][lang]
    stem = marker.removesuffix(" -")
    literal = re.escape(marker)
    loose = r"\s+".join(map(re.escape, stem.split()))
    return (
        re.compile(literal + SUFFIX),
        re.compile(literal + r"\s*\(?([A-J])\)?"),
        re.compile(literal + r" \(?([A-J])(?![a-zA-Z0-9_])\)?"),
        re.compile("(?i:" + loose + r")[\s:：\-–—*_=($\[`]{0,24}([A-J])(?![A-Za-z0-9_])"),
    )


def unique(options):
    return next(iter(options)) if len(options) == 1 else "-"


def extract(text, lang):
    original, spaces, boundary, flex = rules(lang)
    hit = original.search(text)
    cut = boundary.search(text)
    bounded = cut[1] if cut else "-"
    if hit:
        return hit[1], hit[1], bounded, hit[1]
    candidates = set(flex.findall(text)) | set(BOX.findall(text))
    last = FINAL.search(text)
    if last:
        candidates.add(last[1] or last[2])
    return "-", unique(set(spaces.findall(text))), bounded, unique(candidates)


def delta(a, b):
    def sign(x, y):
        return (x > y) - (x < y)

    changes = []
    for i, j in combinations(range(4), 2):
        x, y = sign(a[i], a[j]), sign(b[i], b[j])
        if x != y:
            changes.append([i, j, "tie" if x * y == 0 else "flip"])
    return changes


def apply(panel, edits):
    by_id = {idx: [y, [list(r) for r in rows]] for idx, y, rows in panel["items"]}
    for idx, j, i, p in edits:
        by_id[idx][1][j][i] = p
    items = [[idx, y, ["".join(row) for row in rows]] for idx, (y, rows) in by_id.items()]
    return dict(items=items, languages=LANGS, models=MODELS)


def score(folder, transfer):
    suffix, _, subjects = design(transfer)
    files = json.loads((HERE / (suffix + "files.json")).read_bytes())["objects"]
    source = json.loads((HERE / (suffix + "panels.json")).read_bytes())
    result = {}
    for subject in subjects:
        panel = source[subject]
        table = {idx: cols for idx, _, cols in panel["items"]}
        edits = {k: [] for k in POLICIES}
        for lang, i in KEYS:
            slot = f"{lang}-{i}-"

            def read(key):
                return raw_file(folder, slot + key, files[slot + key])

            task = f"mmlu_prox_{lang}_{subject}"
            cfg = json.loads(read("results"))["configs"][task]["filter_list"]
            need(
                cfg
                == [
                    dict(
                        name="custom-extract",
                        filter=[
                            dict(function="regex", regex_pattern=SPEC["markers"][lang] + SUFFIX),
                            dict(function="take_first"),
                        ],
                    )
                ],
                "scorer drift",
            )
            j = LANGS.index(lang)
            for line in read(subject).splitlines():
                row = json.loads(line)
                idx = str(row["doc"]["question_id"])
                resp = row["resps"]
                need(
                    len(resp) == len(resp[0]) == 1 and isinstance(resp[0][0], str),
                    "generation shape",
                )
                codes = extract(resp[0][0], lang)
                need(codes[0] == table[idx][j][i], "filter drift " + task + " " + idx)
                for policy, x in zip(POLICIES, codes, strict=True):
                    if x != codes[0]:
                        edits[policy].append([idx, j, i, x])
        result[subject] = edits
    name = "transfer" if transfer else "primary"
    source[name] = dict(
        models=MODELS, languages=LANGS, items=[r for s in subjects for r in source[s]["items"]]
    )
    need(len({r[0] for r in source[name]["items"]}) == len(source[name]["items"]), "pooled IDs")
    result[name] = {policy: [r for k in subjects for r in result[k][policy]] for policy in POLICIES}
    decisions = {}
    flip = tie = 0
    for k, edits in result.items():
        profiles = {}
        for policy, changes in edits.items():
            obj = apply(source[k], changes)
            record = study(obj, True)
            profiles[policy] = record
            record["changes"] = delta(profiles["published"]["hits"], record["hits"])
        print(
            k,
            [
                (key, len(edits[key]), v["hits"], v["top"], v["changes"])
                for key, v in profiles.items()
            ],
            flush=True,
        )
        if k != name:
            for _, _, mode in profiles["flex"]["changes"]:
                flip += int(mode == "flip")
                tie += int(mode == "tie")
        decisions[k] = profiles
    print(name, "strict flips", flip, "tie transitions", tie, "target met", flip + tie >= 1)
    return dict(edits={k: result[k] for k in subjects}, decisions=decisions)


def run(folder, record):
    results = {key: score(folder, key == "transfer") for key in ("primary", "transfer")}
    pin("formats", results, record)


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("folder", type=Path)
    ap.add_argument("--record", action="store_true")
    args = ap.parse_args()
    run(args.folder, args.record)
