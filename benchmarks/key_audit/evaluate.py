"""Reveal external annotations only after checking every frozen ranking and item index."""

import argparse
import hashlib
import json
from collections import Counter
from functools import lru_cache
from math import comb
from pathlib import Path

import numpy as np
import pyarrow as pa
from acquire import ROOT, SUBJECTS, verify
from scipy.stats import binomtest
from screen import LETTERS, METHODS, ORDER, SEEDS, fingerprint, normalize

from reprocheck.key_bounds import shared_limits

BUDGETS = (0, 1, 2, 5, 10, 20, 50, 100)
MODES = ("individual", "holm")


def require(condition, message):
    if not condition:
        raise ValueError(message)


@lru_cache(maxsize=None)
def cutoffs(n, family):
    # For p < 1 the numerator is twice the inclusive lower binomial tail.
    # From the centre, subtract mass until every remaining test would pass.
    k = n // 2
    mass = comb(n, k)
    total = 1 << n
    tail = (total + (mass if n % 2 == 0 else 0)) // 2
    limits = []
    while k >= 0:
        how_many = min(family, total // (40 * tail))
        limits.append(how_many)
        if how_many == family:
            break
        tail -= mass
        mass = mass * k // (n - k + 1)
        k -= 1
    return limits


def decisions(a, b, validate=False):
    family = len(a)
    thresholds = []
    for x, y in zip(a.tolist(), b.tolist(), strict=True):
        limits = cutoffs(x + y, family)
        thresholds.append(limits[min(len(limits) - 1, abs(x - y) // 2)])
    allowed = np.array(thresholds)
    order = np.argsort(-allowed, kind="stable")
    holm = np.zeros(family, dtype=bool)
    holm[order] = np.logical_and.accumulate(allowed[order] >= np.arange(family, 0, -1))
    result = {"individual": allowed > 0, "holm": holm}
    if validate:
        p = np.array(
            [
                binomtest(int(x), int(x + y)).pvalue if x + y else 1.0
                for x, y in zip(a, b, strict=True)
            ]
        )
        require(np.array_equal(p <= 0.05, result["individual"]), "binomial mismatch")
        rank = np.argsort(p, kind="stable")
        check = np.logical_and.accumulate(p[rank] * np.arange(family, 0, -1) <= 0.05)
        require(np.array_equal(check, holm[rank]), "Holm mismatch")
    return result


def paired(matrix):
    mat = matrix.astype(np.int64)
    full = mat.T @ (1 - mat)
    i, j = np.triu_indices(len(full), 1)
    return full[i, j], full[j, i]


def state(a, b, validate=False):
    return {"x": a, "y": b, "gap": a - b, **decisions(a, b, validate)}


def transitions(original, new):
    return {
        "strict_leader_reversals": int(np.count_nonzero(original["gap"] * new["gap"] < 0)),
        "including_ties": int(np.count_nonzero(np.sign(original["gap"]) != np.sign(new["gap"]))),
        **{
            m: {
                "before": int(original[m].sum()),
                "after": int(new[m].sum()),
                "gained": int((~original[m] & new[m]).sum()),
                "lost": int((original[m] & ~new[m]).sum()),
                "changed": int((original[m] ^ new[m]).sum()),
            }
            for m in MODES
        },
    }


def candidates(row, integral_floats=False):
    old = row["answer"]
    raw = row["correct_answer"]
    if integral_floats and isinstance(raw, float) and raw.is_integer():
        raw = int(raw)
    value = "" if raw is None else str(raw).strip()
    poss = set()
    if len(value) == 1 and value.upper() in LETTERS:
        poss.add(LETTERS.index(value.upper()))
    if len(value) == 1 and value in "01234":
        poss.update((int(value), int(value) - 1))
    text = [
        i for i, item in enumerate(row["choices"]) if value and normalize(item) == normalize(value)
    ]
    if len(text) == 1:
        poss.add(text[0])
    allowed = set(range(4)) - {old}
    return sorted((poss & allowed) or allowed)


def annotations(raw, index, answers):
    source = {
        sub: pa.ipc.open_stream(raw / "redux" / (sub + ".arrow")).read_all().to_pylist()
        for sub in SUBJECTS
    }
    rows = [source[sub][j] for original, sub, j in index]
    require(
        all(r["answer"] == k for r, k in zip(rows, answers, strict=True)), "label index mismatch"
    )
    kinds = [str(r["error_type"] or "").strip() for r in rows]
    bad = np.array([kind == "wrong_groundtruth" for kind in kinds])
    broader = np.array([kind not in ("", "ok") for kind in kinds])
    possible = [
        candidates(r) if wrong else [r["answer"]] for r, wrong in zip(rows, bad, strict=True)
    ]
    extra = [
        candidates(r, True) if wrong else [r["answer"]] for r, wrong in zip(rows, bad, strict=True)
    ]
    encoding = Counter()
    for r, wrong in zip(rows, bad, strict=True):
        if wrong:
            val = r["correct_answer"]
            if isinstance(val, str):
                category = (
                    "letter"
                    if len(val.strip()) == 1 and val.strip().upper() in LETTERS
                    else "other_text"
                )
                if len(val.strip()) == 1 and val.strip() in "01234":
                    category = "digit_string"
            else:
                category = type(val).__name__
            encoding[category] += 1
    return dict(Counter(kinds)), bad, broader, possible, extra, dict(encoding)


def exclusion(scores, flag, orders, subjects):
    n, m = scores.shape
    a, b = paired(scores)
    original = state(a, b, True)
    after = state(*paired(scores[~flag]), True)
    per_item = scores.sum(axis=1)
    events = per_item * (m - per_item) * flag
    population = int(events.sum())

    def count(kept, order, percent):
        budget = (int(kept.sum()) * percent + 99) // 100
        ids = order[kept[order]][:budget]
        reviewed = ids[flag[ids]]
        remaining = (flag & kept).copy()
        remaining[reviewed] = False
        missed = scores[remaining].sum(axis=0)
        gap_error = int(np.triu(np.abs(missed[:, None] - missed[None, :]), 1).sum())
        return reviewed, {
            "budget": budget,
            "hits": int(len(reviewed)),
            "captured_events": int(events[reviewed].sum()),
            "gap_error": gap_error,
        }

    def curve(order):
        rows = []
        for p in BUDGETS:
            reviewed, metrics = count(np.ones(n, dtype=bool), order, p)
            u, v = paired(scores[reviewed])
            current = state(a - u, b - v)
            require(
                int(np.abs(after["gap"] - current["gap"]).sum()) == metrics["gap_error"],
                "marginal sum mismatch",
            )
            for mode in MODES:
                moved = current[mode] ^ original[mode]
                final = after[mode] ^ original[mode]
                metrics[mode] = {
                    "recovered": int((moved & final).sum()),
                    "spurious": int((moved & ~final).sum()),
                    "errors": int((after[mode] ^ current[mode]).sum()),
                }
            rows.append(metrics)
        require(
            rows[-1]["gap_error"] == 0 and rows[-1]["captured_events"] == population,
            "final mismatch",
        )
        return rows

    def success(x, y):
        return x["captured_events"] > y["captured_events"] and x["gap_error"] < y["gap_error"]

    all_methods = [curve(order) for order in orders]
    named = dict(zip(METHODS, all_methods[: len(METHODS)], strict=True))
    random = all_methods[len(METHODS) :]
    require(len(random) == SEEDS, "invalid random controls")
    sensitivity = {}
    for sub in sorted(set(subjects)):
        keep = np.asarray([name != sub for name in subjects])
        x, y = [count(keep, order, 5)[1] for order in orders[:2]]
        sensitivity[sub] = {
            "event_advantage": x["captured_events"] - y["captured_events"],
            "gap_error_reduction": y["gap_error"] - x["gap_error"],
            "pass": success(x, y),
        }
    return (
        {
            "removed": int(flag.sum()),
            "events": population,
            "outcomes": transitions(original, after),
            "primary_pass": success(named["impact"][3], named["consensus"][3]),
            "methods": named,
            "subject_deletions": sensitivity,
            "deletions_passing": sum(row["pass"] for row in sensitivity.values()),
        },
        random,
        original,
        after,
    )


def rekey(scores, decoded, answer, bad, possible):
    ok = np.all((decoded == answer[:, None]) == scores, axis=1)
    selected = ok & bad
    ids = np.flatnonzero(selected)
    older = answer.copy()
    for k in ids:
        if len(possible[k]) == 1:
            older[k] = possible[k][0]
    n = int(selected.sum())
    choices = Counter(len(possible[k]) for k in ids)
    start = state(*paired(scores[ok]), True)
    point = state(*paired(decoded[ok] == older[ok, None]), True)
    fixed = paired(scores[ok & ~bad])
    result = {
        "items": int(ok.sum()),
        "excluded": int((~ok).sum()),
        "marked": n,
        "admissible_counts": dict(sorted(choices.items())),
        "point": transitions(start, point),
        "scenarios": {},
    }
    rows = []
    for mode in ("any_other", "suggested"):
        allowed = [
            sorted(set(range(4)) - {int(answer[k])}) if mode == "any_other" else possible[k]
            for k in ids
        ]
        data = decoded[ids]
        counts = Counter()
        pairs = []
        for j, (u, v) in enumerate(zip(*np.triu_indices(data.shape[1], 1))):

            def changes():
                for x, y, keys in zip(
                    data[:, u].tolist(), data[:, v].tolist(), allowed, strict=True
                ):
                    effects = [(x == key) - (y == key) for key in keys]
                    yield min(effects), max(effects)

            out = shared_limits(int(fixed[0][j]), int(fixed[1][j]), changes(), "0.05")
            sign = out["decision"]
            forced = sign != "undetermined" and (sign == "reject") != bool(start["individual"][j])
            counts[sign] += 1
            counts["forced"] += int(forced)
            counts["gap_outside"] += int(
                not out["correct_count_difference"][0]
                <= start["gap"][j]
                <= out["correct_count_difference"][1]
            )
            pairs.append(
                [
                    sign,
                    forced,
                    out["correct_count_difference"],
                    out["min_p_discordant_counts"],
                    out["max_p_discordant_counts"],
                ]
            )
        result["scenarios"][mode] = {
            k: counts[k] for k in ("reject", "retain", "undetermined", "forced", "gap_outside")
        }
        rows.append(pairs)
    return result, rows, start, point


def run(raw, cache):
    verify(raw)
    lock = json.loads(ORDER.read_text())
    data = np.load(cache / "screen.npz", allow_pickle=False)
    scores, decoded, answer, targets, orders = (
        data[k] for k in ("scores", "decoded", "answer", "targets", "orders")
    )
    index = json.loads((cache / "index.json").read_text())
    require(fingerprint(index) == lock["index_sha256"], "item index changed")
    require(np.array_equal(answer, [r[0] for r in index]), "original key changed")
    for field, arr in (("score_sha256", scores), ("decoded_sha256", decoded)):
        require(hashlib.sha256(arr.tobytes()).hexdigest() == lock[field], "scores changed")
    require([fingerprint(r.tolist()) for r in orders] == lock["orders_sha256"], "orders changed")
    from acquire import MODELS

    require([MODELS[i][1] for i in targets] == lock["targets"], "target models changed")
    labels, bad, broader, possible, extra, encoding = annotations(raw, index, answer)
    target = scores[:, targets]
    dropped, rnd, original, after = exclusion(target, bad, orders, [r[1] for r in index])
    all_removed = state(*paired(target[~broader]), True)
    replacement, limits, literal, point = rekey(target, decoded[:, targets], answer, bad, possible)
    exploratory, other_limits, _, extra_point = rekey(
        target, decoded[:, targets], answer, bad, extra
    )
    pairs = []

    def evidence(entry, j):
        return [
            int(entry["x"][j]),
            int(entry["y"][j]),
            bool(entry["individual"][j]),
            bool(entry["holm"][j]),
        ]

    for j, (u, v) in enumerate(zip(*np.triu_indices(len(targets), 1))):
        pairs.append(
            {
                "indices": [int(u), int(v)],
                "original": evidence(original, j),
                "removed": evidence(after, j),
                "non_ok_removed": evidence(all_removed, j),
                "literal": evidence(literal, j),
                "point": evidence(point, j),
                "any_other": limits[0][j],
                "suggested": limits[1][j],
                "exploratory_point": evidence(extra_point, j),
                "exploratory_suggested": other_limits[1][j],
            }
        )
    result = {
        "items": len(scores),
        "target_models": len(targets),
        "pairs": len(pairs),
        "annotations": labels,
        "percent": BUDGETS,
        "drop": dropped,
        "all_non_ok": {
            "removed": int(broader.sum()),
            "outcomes": transitions(original, all_removed),
        },
        "rekey": replacement,
        "suggestion_types": encoding,
        "exploratory_integral_floats": exploratory,
    }
    return {"summary": result, "pairs": pairs, "random": rnd}


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--raw", type=Path, required=True)
    parser.add_argument("--cache", type=Path, required=True)
    parser.add_argument("--write", action="store_true")
    args = parser.parse_args()
    output = run(args.raw, args.cache)
    folder = ROOT / "results"
    if args.write:
        folder.mkdir(exist_ok=True)
    for name, values in output.items():
        file = folder / (name + ".json")
        text = (
            json.dumps(
                values,
                sort_keys=True,
                separators=(",", ":"),
                indent=2 if name == "summary" else None,
            )
            + "\n"
        )
        if args.write:
            with file.open("x") as f:
                f.write(text)
        else:
            require(file.read_text() == text, "changed " + name)
        print(
            "MATCH" if not args.write else "SAVED", name, hashlib.sha256(text.encode()).hexdigest()
        )
