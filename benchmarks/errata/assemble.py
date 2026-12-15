"""Build replay inputs from the pinned tables. No question text is exported."""

import argparse
import csv
from collections import Counter
from pathlib import Path
from hashlib import sha1
import json
import re

from collect import HERE, SUBJECTS, SPEC, f


def read(path):
    return json.loads(path.read_bytes())


def save(name, data, record):
    path = HERE / (name + ".json")
    blob = f.encode(data)
    if record:
        with path.open("xb") as stream:
            stream.write(blob)
    f.need(path.read_bytes() == blob, "drift " + name)
    print("MATCH", name, f.sha(blob), flush=True)


def proposals(folder, by_source):
    tables = []
    for t in (
        "mmlu-prox/carried_over.csv",
        "mmlu-pro/issues.csv",
        "mmlu-pro/stemez_and_duplicates.csv",
    ):
        path = folder / Path(t).name
        blob = path.read_bytes()
        f.need(
            sha1(b"blob " + str(len(blob)).encode() + b"\0" + blob).hexdigest() == SPEC["blobs"][t],
            "audit drift",
        )
        with path.open(encoding="utf-8", newline="") as stream:
            tables.append(list(csv.DictReader(stream)))
    listed = tables[0]
    evidence = tables[1] + tables[2]
    reports = {int(x["question_id"]): x for x in evidence}
    f.need(
        len(reports) == len(evidence) == 88
        and len(listed) == 89
        and 6492 not in reports
        and set(reports) | {6492} == {int(r["mmlu_pro_id"]) for r in listed},
        "nonunique issue",
    )
    flags = []
    for r in listed:
        j = int(r["mmlu_pro_id"])
        if j == 6492:
            f.need(r["status"] == "resolved" and j not in by_source, "expected absent copy")
            flags.append(dict(pro=j, status="absent"))
            continue
        issue = reports[j]
        why = r["problem_in_mmlu_pro"]
        f.need(r["src"] == issue["src"] and why == issue["type"], "issue identity " + str(j))
        k, src, key, allowed, subject, _ = by_source[j]
        f.need(str(k) == r["mmlu_prox_id"] and src == r["src"], "crosswalk")
        f.need(re.match("[A-J](:|$)", issue["mmlu_pro_key"]), "missing old key")
        old = issue["mmlu_pro_key"][0]
        action = None
        if j == 6491:
            f.need(
                r["status"] == "resolved" and old == "G" and key == "F" and "G" in allowed,
                "expected rekey",
            )
            status = "resolved"
        else:
            f.need(r["status"] == "still present" and old == key, "unexpected key drift")
            if "no correct option" in why:
                status = "withdraw"
                action = "~"
            elif why in (
                "wrong key",
                "wrong key (introduced)",
                "wrong key (inherited from source)",
                "wrong key as printed",
            ):
                f.need(re.match("[A-J]:", issue["should_be"]), "not one letter")
                action = issue["should_be"][0]
                f.need(action != old and action in allowed, "unavailable proposal")
                status = "replace"
            else:
                status = "outside"
        flags.append(
            dict(
                pro=j, id=str(k), subject=subject, status=status, action=action, key=key, issue=why
            )
        )
    return flags


def align(folder, record):
    source = read(HERE / "files.json")
    f.need(source["protocol"] == f.sha((HERE / "protocol.json").read_bytes()), "protocol hash")
    previous = {}
    for prefix in ("", "transfer_"):
        old = read(f.HERE / (prefix + "files.json"))["objects"]
        for name, entry in old.items():
            f.need(all(source["objects"][name][k] == v for k, v in entry.items()), "old manifest")
        previous.update(read(f.HERE / (prefix + "panels.json")))

    def get(lang, i, s):
        name = f"{lang}-{i}-{s}"
        blob = f.read(folder / (name + ".gz"), 5000000)
        f.need(f.sha(blob) == source["objects"][name]["compact"], "compact data drift")
        return json.loads(blob)

    by_source = {}
    conflicts = []
    slot_drift = []
    scores = {}
    subjects = {}
    padding = Counter()
    for s in SUBJECTS:
        entries = {(lang, i): get(lang, i, s) for lang, i in f.KEYS}
        base = entries["en", 0]
        n = len(base)
        for (lang, i), tbl in entries.items():
            f.need(len(tbl) == n, "row count")
            hits = 0
            for pos, row in enumerate(tbl):
                f.need(
                    row[:4] == base[pos][:4]
                    and row[4] == entries[lang, 0][pos][4]
                    and row[5] == entries[lang, 0][pos][5]
                    and row[7:] == base[pos][7:],
                    "row misalignment",
                )
                hits += row[3] == row[6]
                if row[6] != "-" and row[6] not in row[4]:
                    padding[s] += 1
            sizes, acc = get(lang, i, "results")[s]
            f.need(
                sizes == dict(original=n, effective=n) and abs(acc - hits / n) < 1e-12,
                "published accuracy mismatch",
            )
            scores[f"{lang}-{i}-{s}"] = [n, hits, acc]
        rows = []
        for pos, (k, j, src, key, letters, digest, _, *conflict) in enumerate(base):
            variants = {
                lang: entries[lang, 0][pos][4]
                for lang in f.LANGS
                if entries[lang, 0][pos][4] != letters
            }
            if variants:
                slot_drift.append([k, j, letters, variants])
                letters = "".join(c for c in letters if all(c in v for v in variants.values()))
            f.need(j not in by_source and key in letters, "source or target")
            by_source[j] = (k, src, key, letters, s, digest)
            if conflict:
                conflicts.append([k, j, key, *conflict])
            codes = [
                "".join(entries[lang, i][pos][6] for i in range(len(f.MODELS))) for lang in f.LANGS
            ]
            rows.append([str(k), key, codes, letters])
        if s in previous:
            f.need([r[:3] for r in rows] == previous[s]["items"], "prior item drift")
        subjects[s] = rows
    f.need(len({x[0] for x in by_source.values()}) == len(by_source), "repeated ProX ID")
    f.need(conflicts == [[3787, 3983, "C", ["C", 1]]], "new conflict in metadata")
    f.need(slot_drift == [[3299, 3492, "ABCDEFGHIJ", {"zh": "ABCDEFGHJ"}]], "new slot disagreement")
    audit = proposals(folder, by_source)
    edits = [[r["id"], r["action"]] for r in audit if r.get("action")]
    panel = dict(models=f.MODELS, languages=f.LANGS, subjects=subjects, edits=edits)
    print(
        len(by_source),
        "questions",
        len(scores),
        "scores",
        dict(Counter(x["status"] for x in audit)),
    )
    print("padded responses", dict(padding), "index conflicts", conflicts)
    save("panel", panel, record)
    save(
        "alignment",
        dict(
            scores=scores,
            conflicts=conflicts,
            slot_drift=slot_drift,
            unavailable=dict(padding),
            audit=audit,
            partial=sum(len(x[3]) < 10 for x in by_source.values()),
        ),
        record,
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("folder", type=Path)
    parser.add_argument("--record", action="store_true")
    args = parser.parse_args()
    align(args.folder, args.record)
