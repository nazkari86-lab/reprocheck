"""Strict join of publisher traces. Export only compact codes and provenance checks."""

import argparse
from collections import Counter
import json
from pathlib import Path

from fetch import HERE, KEYS, LANGS, MODELS, design, encode, need, pin, raw_file, sha

LETTERS = "ABCDEFGHIJ"


def align(folder, record, transfer=False):
    suffix, plan, subjects = design(transfer)
    files = json.loads((HERE / (suffix + "files.json")).read_bytes())
    need(sha(plan.read_bytes()) == files["protocol"], "changed design")
    rows = {}
    report = {}
    for subject in subjects:
        reference = None
        traces = {}
        for lang, i in KEYS:
            slot = f"{lang}-{i}-"

            def read(k):
                return raw_file(folder, slot + k, files["objects"][slot + k])

            task = "mmlu_prox_" + lang + "_" + subject
            summary = json.loads(read("results"))
            need(summary["model_name_sanitized"] == MODELS[i], "model alias")
            entries = read(subject).splitlines()
            n = len(entries)
            need(
                0 < n and summary["n-samples"][task] == dict(original=n, effective=n),
                "size " + slot + subject,
            )
            panel = {}
            text = {}
            labels = {}
            hits = 0
            invalid = Counter()
            for line in entries:
                item = json.loads(line)
                doc = item["doc"]
                k = doc["question_id"]
                source = doc["question_id_src"]
                need(type(k) is int and type(source) is int and k not in panel, "duplicate ID")
                y = doc["answer"]
                need(
                    y in list(LETTERS)
                    and item["target"] == y
                    and doc["answer_index"] == LETTERS.index(y)
                    and doc["category"].replace(" ", "_") == subject,
                    "label or category",
                )
                need(
                    item["metrics"] == ["exact_match"]
                    and item["filter"] == "custom-extract"
                    and len(item["filtered_resps"]) == 1,
                    "scoring",
                )
                p = item["filtered_resps"][0]
                if p not in list(LETTERS):
                    need(p == "[invalid]", "unrecognized filtered response " + str(p)[:32])
                    invalid[p] += 1
                    p = "-"
                need(item["exact_match"] == int(p == y), "exact-match mismatch " + slot + subject)
                hits += int(p == y)
                labels[k] = [source, doc["src"], y]
                text[k] = sha(
                    encode([doc["question"], *[doc["option_" + str(j)] for j in range(10)]])
                )
                panel[k] = p
            need(len({k[0] for k in labels.values()}) == n, "source ID collision")
            if reference is None:
                reference = labels
            need(labels == reference, "inconsistent qid, source or target " + slot + subject)
            digest = sha(encode(text))
            if i:
                need(
                    digest == report[lang + "-0-" + subject]["texts"],
                    "different prompts within language",
                )
            published = summary["results"][task]["exact_match,custom-extract"]
            need(abs(hits / n - published) < 1e-12, "published accuracy " + task)
            report[slot + subject] = dict(
                texts=digest,
                labels=sha(encode(labels)),
                n=n,
                hits=hits,
                invalid=sum(invalid.values()),
                accuracy=published,
            )
            traces[lang, i] = panel
        items = [
            [
                str(k),
                reference[k][2],
                ["".join(traces[lang, i][k] for i in range(len(MODELS))) for lang in LANGS],
            ]
            for k in sorted(reference)
        ]
        rows[subject] = dict(models=MODELS, languages=LANGS, items=items)
        print(subject, len(items), "questions", flush=True)
    count = sum(len(p["items"]) for p in rows.values())
    need(
        len({r[0] for p in rows.values() for r in p["items"]}) == count,
        "question IDs across subjects",
    )
    print(
        "questions",
        count,
        "cells",
        count * len(LANGS),
        "predictions",
        sum(r["n"] for r in report.values()),
        "invalid",
        sum(r["invalid"] for r in report.values()),
        "metrics",
        len(report),
    )
    pin(suffix + "panels", rows, record)
    pin(suffix + "alignment", report, record)


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("folder", type=Path)
    ap.add_argument("--record", action="store_true")
    ap.add_argument("--transfer", action="store_true")
    args = ap.parse_args()
    align(args.folder, args.record, args.transfer)
