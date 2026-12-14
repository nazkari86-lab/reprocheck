"""Replay supplied scores and compare two external evaluation pipelines to discovery."""

from __future__ import annotations
import argparse
import json
import re
import string
from collections import Counter, defaultdict
from pathlib import Path
from itertools import combinations
from fractions import Fraction

import pyarrow.parquet as pq
from scipy.stats import binomtest
from unidecode import unidecode

from acquire import inputs, verify
from majority import read_paths
from reprocheck.grading import GradingAudit
from reprocheck.paired import exact_p

# Explicit compatibility parsers independently implemented from published sources.
HASH_NUMBER = re.compile(r"#### (-?[0-9.,]+)")
D_MARKERS = [re.compile(k + r"\s*[^\d]*(\d+)", re.IGNORECASE) for k in ("the answer is", "answer:")]


def d_answer(response):
    text = unidecode(response)
    for prefix in ("</think>", "assistant\n"):
        text = text.rsplit(prefix, 1)[-1]
    if "[/INST]\n" in text:
        text = " ".join(text.split("[/INST]\n")[1:]).replace("[INST]", "")
    text = text.rsplit("<|assistant|>\n", 1)[-1]
    for token in (
        "<|end|>",
        "<|system|>",
        "<end_of_turn>",
        "<eos>",
        "</s>",
        "<|im_end|>",
        "<|endoftext|>",
        "|||IP_ADDRESS|||",
    ):
        text = text.replace(token, "")
    text = text.strip().replace("<number> ", "")
    for pattern in D_MARKERS:
        m = pattern.search(text)
        if m:
            return m[1]
    m = re.match(r"\d+", text)
    return m[0] if m else None


def token(text):
    match = HASH_NUMBER.search(text)
    return match[1] if match else None


def integer_equivalent(x, y):
    # Integer formatting round trips exclude leading zeros, signs and bad separators.
    if not x or not y or x == y or len(x) > 1024 or len(y) > 1024:
        return False
    a = x.replace(",", "")
    if not a.isascii() or not a.isdecimal():
        return False
    n = int(a)
    return {x, y} == {str(n), format(n, ",")}


def sign(x):
    return int(x > 0) - int(x < 0)


def decision(x, y):
    p = exact_p(x, y)
    independent = binomtest(x, x + y).pvalue if x + y else 1.0
    assert abs(float(p) - independent) < 1e-11
    assert (p <= Fraction(1, 20)) == (independent <= 0.05)
    return [x, y, float(p), p <= Fraction(1, 20)]


def effects(audit, edits):
    totals = Counter(
        {
            "pairs": 0,
            "changed_decision": 0,
            "new_reject": 0,
            "lost_reject": 0,
            "reversal": 0,
            "tie_change": 0,
        }
    )
    cases = []
    eligible = [m for m, v in audit.by_model.items() if v.keys() == audit.items]
    for a, b in combinations(sorted(eligible), 2):
        old = Counter()
        new = Counter()
        for i in audit.items:
            x, y = audit.by_model[a][i][1], audit.by_model[b][i][1]
            old[x, y] += 1
            new[edits.get((i, a), x), edits.get((i, b), y)] += 1
        left, right = (decision(c[1, 0], c[0, 1]) for c in (old, new))
        totals["pairs"] += 1
        s, t = (sign(r[0] - r[1]) for r in (left, right))
        if left[-1] != right[-1]:
            totals["changed_decision"] += 1
            totals["new_reject" if right[-1] else "lost_reject"] += 1
        if s != t:
            totals["reversal" if s * t < 0 else "tie_change"] += 1
        if s != t or left[-1] != right[-1]:
            cases.append([a, b, left, right])
    return {
        "complete_systems": len(eligible),
        "edited_cells": len(edits),
        "counts": dict(totals),
        "changed": cases,
    }


def official(raw):
    rows = pq.read_table(raw / "official.parquet").to_pylist()
    result = {r["question"]: r["answer"] for r in rows}
    assert len(rows) == len(result) == 1319
    assert all(token(r) for r in result.values())
    return result


def discovery(raw, gold):
    targets = defaultdict(list)
    for i, answer in enumerate(gold.values()):
        helm = answer.replace("####", "The answer is").replace("\n", " ") + "."
        targets[helm].append((i, token(answer)))
    rows = pq.read_table(raw / "discovery.parquet").to_pylist()
    audit = GradingAudit()
    diff = Counter({"extraction": 0, "stored_grade": 0, "replayed_grade": 0})
    targets_per_item = {}
    negative = Counter()
    edits = {}
    canonical = {}
    examples = []
    for r in rows:
        i, m, grade = r["item_id"], r["model_id"], r["score"]
        assert grade in (0, 1)
        grade = int(grade)
        label, extracted = r["label"], r["cleaned_response"]
        parsed = d_answer(r["response"])
        diff["extraction"] += parsed != extracted
        diff["stored_grade"] += grade != (extracted == label)
        diff["replayed_grade"] += grade != (parsed == label)
        audit.add(i, m, extracted, grade, label)
        if not grade and integer_equivalent(label, extracted):
            edits[i, m] = 1
        matches = targets[r["full_label"]]
        if len(matches) != 1:
            diff["unaligned_records"] += 1
            continue
        number, short = matches[0]
        assert targets_per_item.setdefault(i, number) == number
        # Reconstruct the short label using the public score_math label transform.
        expected = short.strip(string.punctuation)
        if expected != label:
            diff["stored_label_vs_public_transform"] += 1
        strict = int(extracted == expected)
        if strict != grade:
            canonical[i, m] = strict
        if short.startswith("-"):
            negative["records"] += 1
            if grade:
                negative["accepted"] += 1
                # Characterize explicit negative tokens; do not silently mark them wrong.
                body = unidecode(r["response"]).replace("<number>", "")
                pat = r"the answer is\s*(?:\\\()?\s*" + re.escape(short) + r"(?!\d)"
                negative["accepted_with_explicit_minus"] += bool(re.search(pat, body, re.I))
        if parsed != extracted:
            examples.append([i, m])
    assert len(set(targets_per_item.values())) == len(targets_per_item)
    stats = {
        "summary": audit.summary(),
        "replay_mismatches": dict(diff),
        "extraction_difference_examples": sorted(examples)[:10],
        "unique_official_items": len(targets_per_item),
        "negative_targets": dict(negative),
        "equivalent_zeros": len(edits),
        "numeric_alternative": effects(audit, edits),
        "single_strict_reference": effects(audit, canonical),
    }
    return audit, stats


def leaderboard(raw, gold):
    audit = GradingAudit()
    gold_id = {q: str(i) for i, q in enumerate(gold)}
    stress = {}
    stats = Counter(
        {
            "replay_disagreements": 0,
            "equivalent_zeros": 0,
            "raw_equivalent_zeros": 0,
            "unmatched": 0,
            "different_supplied_solution": 0,
        }
    )
    per_model = {}
    for m in sorted(inputs().keys() - {"discovery", "official"}):
        path = raw / (m + ".parquet")
        cols = set(pq.read_schema(path).names)
        rows = pq.read_table(
            path,
            columns=sorted(
                cols & {"example", "metrics", "acc", "predictions", "question", "answer"}
            ),
        ).to_pylist()
        seen = set()
        changes = Counter()
        for r in rows:
            q = r["example"]
            assert q not in seen
            seen.add(q)
            if q not in gold or q != r.get("question", q):
                changes["unmatched"] += 1
                continue
            if "answer" in r:
                changes["supplied_solution"] += 1
                changes["different_supplied_solution"] += r["answer"] != gold[q]
            if len(r["predictions"]) != 1 or not isinstance(r["predictions"][0], str):
                changes["missing_or_multiple_predictions"] += 1
                continue
            score = (r.get("metrics") or r)["acc"]
            assert score in (0, 1)
            score = int(score)
            i = gold_id[q]
            x, y = token(r["predictions"][0]), token(gold[q])
            answer = x.replace(",", "") if x else None
            expected = y.replace(",", "")
            audit.add(i, m, answer, score, y)
            changes["replay_disagreements"] += score != (answer == expected)
            changes["equivalent_zeros"] += not score and integer_equivalent(answer, y)
            changes["raw_equivalent_zeros"] += not score and integer_equivalent(x, y)
            changes["parsed"] += answer is not None
            if score and integer_equivalent(x, y):
                changes["counterfactual"] += 1
                stress[i, m] = 0
        stats.update(changes)
        per_model[m] = {"records": len(rows), **changes}
    assert audit.items == set(gold_id.values())
    return audit, {
        "summary": audit.summary(),
        "totals": dict(stats),
        "systems": per_model,
        "controlled_no_grouping": effects(audit, stress),
        "controlled_systems": len({m for _, m in stress}),
        "controlled_items": len({i for i, _ in stress}),
    }


def majority(raw, gold):
    audit = GradingAudit()
    edits = {}
    gold_id = {q: str(i) for i, q in enumerate(gold)}
    pairs = {}
    stats = Counter(
        {
            "unmatched": 0,
            "equivalent_zeros": 0,
            "different_literal_target": 0,
            "different_target_after_grouping": 0,
            "missing_grade": 0,
        }
    )
    by_model = {}
    for m, path in read_paths(raw):
        rows = pq.read_table(
            path,
            columns=[
                "problem",
                "problem_id",
                "ground_truth",
                "majority_vote_is_correct",
                "majority_vote_extracted_answer",
            ],
        ).to_pylist()
        count = Counter()
        for r in rows:
            q = r["problem"]
            if q not in gold:
                count["unmatched"] += 1
                continue
            i = gold_id[q]
            x, y, grade = (
                r[k]
                for k in (
                    "majority_vote_extracted_answer",
                    "ground_truth",
                    "majority_vote_is_correct",
                )
            )
            assert pairs.setdefault(i, (r["problem_id"], y)) == (r["problem_id"], y)
            target = token(gold[q])
            count["different_literal_target"] += target != y
            count["different_target_after_grouping"] += target != y and not integer_equivalent(
                target, y
            )
            if grade is None:
                count["missing_grade"] += 1
                continue
            assert grade in (0, 1)
            audit.add(i, m, x, int(grade), y)
            count["equivalent_zeros"] += not grade and integer_equivalent(x, y)
            if not grade and integer_equivalent(x, y):
                edits[i, m] = 1
            count["literal_replay_difference"] += grade != (x == y)
            count["empty_answer"] += not bool(x and x.strip())
        stats.update(count)
        by_model[m] = {"records": len(rows), **count}
    assert len(pairs) == len({v[0] for v in pairs.values()})
    # Exploratory. Count support on questions outside the discovery subset.
    source = (
        pq.read_table(raw / "discovery.parquet", columns=["full_label"])
        .column(0)
        .unique()
        .to_pylist()
    )
    full = set(source)
    covered = {
        str(i)
        for i, solution in enumerate(gold.values())
        if solution.replace("####", "The answer is").replace("\n", " ") + "." in full
    }
    assert len(covered) == len(full) == 1000
    stats["nonoverlap_items"] = len(gold) - len(covered)
    stats["equivalent_zeros_nonoverlap"] = sum(i not in covered for i, m in edits)
    stats["affected_items_nonoverlap"] = len({i for i, m in edits} - covered)
    stats["affected_items"] = len({i for i, m in edits})
    assert set(edits) == set(audit.numeric)
    return audit, {
        "summary": audit.summary(),
        "totals": dict(stats),
        "systems": by_model,
        "numeric_alternative": effects(audit, edits),
    }


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--raw", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    if not __debug__:
        raise ValueError("enable assertions")
    verify(args.raw)
    gold = official(args.raw)
    args.output.mkdir(parents=True, exist_ok=True)
    for source in (leaderboard, majority, discovery):
        audit, stats = source(args.raw, gold)
        name = source.__name__
        (args.output / (name + ".json")).write_text(
            json.dumps(stats, sort_keys=True, indent=2, allow_nan=False) + "\n"
        )
        print(name, {k: v for k, v in stats["summary"].items() if type(v) is int})
        for k, v in stats.items():
            if k in ("summary", "systems"):
                continue
            if isinstance(v, dict) and "counts" in v:
                print(k, v["edited_cells"], v["counts"])
            else:
                print(k, v)


if __name__ == "__main__":
    main()
