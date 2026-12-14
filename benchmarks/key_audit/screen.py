"""Construct rankings from the original key and scores. No Redux error fields."""

import argparse
import hashlib
import json
from collections import Counter
from math import sqrt
from pathlib import Path

import numpy as np
import pyarrow as pa
import pyarrow.parquet as pq
from acquire import MODELS, ROOT, SUBJECTS, verify

ORDER = ROOT / "order.lock.json"
LETTERS = "ABCD"
SEEDS = 32
METHODS = ["impact", "consensus", "influence", "discordance"]


def normalize(value):
    return " ".join(value.split()).casefold()


def canonical(subject, question, choices):
    return json.dumps(
        [subject, normalize(question), list(map(normalize, choices))], separators=(",", ":")
    )


def unique(records):
    seen, duplicate = {}, set()
    for name, value in records:
        if name in seen:
            duplicate.add(name)
        seen[name] = value
    return {k: v for k, v in seen.items() if k not in duplicate}


def selection(raw):
    original = pq.read_table(raw / "mmlu.parquet").to_pylist()
    reference = unique(
        (canonical(r["subject"], r["question"], r["choices"]), r["answer"]) for r in original
    )
    available = []
    size = 0
    for sub in SUBJECTS:
        # Instruct Arrow to decode only the original four-way item, no annotations.
        filename = raw / "redux" / (sub + ".arrow")
        schema = pa.ipc.open_stream(filename).schema
        indices = [schema.get_field_index(k) for k in ("question", "choices", "answer")]
        if min(indices) < 0:
            raise ValueError("Missing item fields")
        opts = pa.ipc.IpcReadOptions(included_fields=indices)
        items = pa.ipc.open_stream(filename, options=opts).read_all()
        if set(items.column_names) != {"question", "choices", "answer"}:
            raise ValueError("Unexpected fields in the screening stage")
        for index, row in enumerate(items.to_pylist()):
            size += 1
            key = canonical(sub, row["question"], row["choices"])
            available.append((key, (row["answer"], sub, index)))
    clean = unique(available)
    kept = {k: v for k, v in clean.items() if reference.get(k) == v[0] and v[0] in range(4)}
    return kept, {
        "mmlu_rows": len(original),
        "mmlu_unique": len(reference),
        "redux_rows": size,
        "redux_unique": len(clean),
        "matching_original": len(kept),
    }


def extract(raw, i, j, sub, wanted):
    def get(kind):
        return json.loads((raw / f"helm/{i:02}/{j:02}-{kind}.json").read_bytes())

    questions = get(0)
    responses = get(1)
    preds = unique((r["instance_id"], r) for r in responses)
    instances = unique((q["id"], q) for q in questions if q["split"] == "test")
    keyed = []
    for name, q in instances.items():
        refs = q["references"]
        if len(refs) != 4:
            continue
        key = canonical(sub, q["input"]["text"], [r["output"]["text"] for r in refs])
        if key in wanted:
            valid = [j for j, ref in enumerate(refs) if "correct" in ref.get("tags", [])]
            keyed.append((key, (name, valid)))
    found = {}
    for key, (idx, valid) in unique(keyed).items():
        if idx not in preds or valid != [wanted[key][0]]:
            continue
        row = preds[idx]
        score = row["stats"].get("exact_match")
        if score not in (0.0, 1.0):
            continue
        raw_response = row["predicted_text"]
        if not isinstance(raw_response, str):
            continue
        token = raw_response.strip()
        found[key] = (token, int(score))
    return found, len(responses)


def collect(raw, count=None):
    allowed, stats = selection(raw)
    records = []
    for i, (_, name, _) in enumerate(MODELS[:count]):
        data = {}
        total = 0
        for j, sub in enumerate(SUBJECTS):
            found, n = extract(raw, i, j, sub, allowed)
            total += n
            data.update(found)
        records.append(data)
        stats.setdefault("runs", []).append([name, total, len(data)])
        if (i + 1) % 10 == 0:
            print("matched runs", i + 1, flush=True)
    keys = sorted(set(allowed).intersection(*records))
    if not keys:
        raise ValueError("No overlap")
    stats["matched"] = len(keys)
    stats["by_subject"] = dict(Counter(allowed[k][1] for k in keys))
    scores = np.zeros((len(keys), len(records)), dtype=np.int8)
    decoded = np.full_like(scores, 4)
    mixed = repeated = 0
    for row, key in enumerate(keys):
        grouped = {}
        for i, data in enumerate(records):
            token, scores[row, i] = data[key]
            if token:
                grouped.setdefault(token, []).append(int(scores[row, i]))
            if len(token) == 1 and token in LETTERS:
                decoded[row, i] = LETTERS.index(token)
        mixed += sum(min(vals) != max(vals) for vals in grouped.values())
        repeated += sum(len(vals) > 1 for vals in grouped.values())
    answer = np.array([allowed[key][0] for key in keys], dtype=np.int8)
    mismatch = (decoded == answer[:, None]) != scores
    stats.update(
        mixed_groups=mixed,
        repeated_groups=repeated,
        mismatched_scores=int(mismatch.sum()),
        items_with_mismatch=int(mismatch.any(axis=1).sum()),
        invalid_letters=int((decoded == 4).sum()),
    )
    return keys, [allowed[key] for key in keys], scores, decoded, answer, stats


def fingerprint(values):
    return hashlib.sha256(json.dumps(values, separators=(",", ":")).encode()).hexdigest()


def rank(keys, scores, decoded, answer, voters, targets):
    voters = sorted(voters, key=lambda i: (-int(scores[:, i].sum()), MODELS[i][1]))[:10]
    votes = np.stack([(decoded[:, voters] == k).sum(axis=1) for k in range(4)], axis=1)
    votes[np.arange(len(keys)), answer] = 0
    c = votes.max(axis=1)
    s = scores[:, targets].astype(np.int64)
    counts = s.T @ (1 - s)
    weights = np.zeros_like(counts)
    for i, j in zip(*np.triu_indices(len(targets), 1)):
        a, b = int(counts[i, j]), int(counts[j, i])
        distance = abs(abs(a - b) - round(1.96 * sqrt(a + b)))
        weights[i, j] = weights[j, i] = 1_000_000 // (1 + distance)
    effect = ((s @ weights) * (1 - s)).sum(axis=1)
    n = s.sum(axis=1)
    discordance = n * (len(targets) - n)
    values = [(c + 1) ** 4 * effect, c, effect, discordance]
    if max(int(v.max()) for v in values) > 2**62:
        raise OverflowError
    hashed = [hashlib.sha256(k.encode()).hexdigest() for k in keys]
    orders = [sorted(range(len(keys)), key=lambda i: (-int(v[i]), hashed[i])) for v in values]
    for seed in range(SEEDS):
        orders.append(
            sorted(
                range(len(keys)),
                key=lambda i: hashlib.sha256((str(seed) + ":" + keys[i]).encode()).digest(),
            )
        )
    return voters, np.asarray(orders, dtype=np.int32)


def screen(raw, cache):
    verify(raw)
    keys, index, scores, decoded, answer, summary = collect(raw)
    first = [i for i, (v, _, _) in enumerate(MODELS) if int(v.split(".")[1]) <= 3]
    targets = [i for i in range(len(MODELS)) if i not in first]
    voters, orders = rank(keys, scores, decoded, answer, first, targets)
    summary.update(
        voters=[MODELS[i][1] for i in voters],
        targets=[MODELS[i][1] for i in targets],
        item_sha256=fingerprint(keys),
        index_sha256=fingerprint(index),
        score_sha256=hashlib.sha256(scores.tobytes()).hexdigest(),
        decoded_sha256=hashlib.sha256(decoded.tobytes()).hexdigest(),
        orders_sha256=[fingerprint(order.tolist()) for order in orders],
    )
    text = json.dumps(summary, sort_keys=True, indent=2) + "\n"
    if ORDER.exists():
        if ORDER.read_text() != text:
            raise ValueError("Rankings or selection changed")
    else:
        with ORDER.open("x") as f:
            f.write(text)
    cache.mkdir(exist_ok=True, parents=True)
    np.savez(
        cache / "screen.npz",
        scores=scores,
        decoded=decoded,
        answer=answer,
        targets=targets,
        orders=orders,
    )
    (cache / "index.json").write_text(json.dumps(index))
    print({k: v for k, v in summary.items() if isinstance(v, int)}, flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--raw", type=Path, required=True)
    parser.add_argument("--cache", type=Path, required=True)
    args = parser.parse_args()
    screen(args.raw, args.cache)
