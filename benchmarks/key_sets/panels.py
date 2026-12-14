"""Materialize the fixed and edited parts of each classification panel."""

import argparse
import json
import sys
from pathlib import Path

import numpy as np
from digits import NAMES, idx, load
from fetch import HERE, check, digest, verify

sys.path.insert(0, str(HERE.parents[1] / "src"))
from reprocheck.public_review import encode  # noqa: E402


def save(name, data, create):
    path = HERE / (name + ".json")
    blob = encode(data)
    if create and not path.exists():
        with path.open("xb") as f:
            f.write(blob)
    check(path.read_bytes() == blob, "mismatch " + name)
    print("MATCH", name, digest(blob), flush=True)


def judged(raw, key, old):
    given = np.load(raw / f"{key}-labels.npy", allow_pickle=False)
    check(len(old) == 10000 and np.array_equal(old, given.ravel()), "original IDs")
    entries = json.loads((raw / f"{key}-votes.json").read_bytes())
    ids = set()
    labels = old.copy()
    trial_counts = {}
    repeated = []
    for row in entries:
        i = row["id"]
        check(type(i) is int and 0 <= i < len(old) and i not in ids, "ID")
        ids.add(i)
        check(row["given_original_label"] == int(old[i]), "mturk identity")
        guess = row["our_guessed_label"]
        check(type(guess) is int and 0 <= guess <= 9, "guess")
        votes = row["mturk"]
        check(all(type(v) is int and v >= 0 for v in votes.values()), "votes")
        n = sum(votes.values())
        check(n > 0, "empty")
        trial_counts[str(n)] = trial_counts.get(str(n), 0) + 1
        if guess == old[i]:
            repeated.append(i)
            check(2 * votes["guessed"] <= n, "majority for repeated class")
        if 2 * votes["guessed"] > n:
            labels[i] = guess
    return labels, dict(judged=len(ids), votes=trial_counts, same_class_ids=repeated)


def pack(names, matrix, classes, old, new, drop, info):
    x = np.ascontiguousarray(matrix, dtype=np.int16)
    check(
        len(set(names)) == len(names) == x.shape[1] and len(old) == len(new) == x.shape[0],
        "matrix shape",
    )
    check(
        x.min() >= -1 and x.max() < classes and min(old) >= 0 and max(old) < classes, "vocabulary"
    )
    edits = np.flatnonzero(old != new)
    check(not drop[edits].any(), "mixed status")
    correct = x == old[:, None]
    base = (correct & ((old == new) & ~drop)[:, None]).sum(axis=0)
    panel = {
        "classes": classes,
        "models": names,
        "fixed": base.tolist(),
        "rows": [[str(i), int(old[i]), x[i].tolist()] for i in edits],
    }
    ref = [int(new[i]) for i in edits]
    hits = ((x == new[:, None]) & ~drop[:, None]).sum(axis=0)
    print(len(old), len(names), len(edits), "changed", int(drop.sum()), "excluded", flush=True)
    return {
        "panel": panel,
        "reference": ref,
        "hits": hits.tolist(),
        "original": correct.sum(axis=0).tolist(),
        "count": len(old),
        "drop": int(drop.sum()),
        "matrix_i16le_sha256": digest(x.astype("<i2").tobytes()),
        "source": info,
    }


def digits(raw, pred):
    y = idx(raw / "t10k-labels-idx1-ubyte.gz", 10000, False)
    labels, info = judged(raw, "mnist", y)
    return pack(NAMES, load(pred), 10, y, labels, np.zeros(len(y), bool), info)


def vision(raw, cv):
    lock = json.loads((HERE.parent / "certificate_cost/sha256.json").read_bytes())
    for name, sha in lock.items():
        check(digest((cv / name).read_bytes()) == sha, "CIFAR hash " + name)

    def data(name):
        return np.load(cv / (name + ".npy"), allow_pickle=False)

    y = data("oracle").ravel()
    check(np.array_equal(y, data("other_oracle").ravel()), "panel identity")
    v = data("votes")
    check(v.shape == (len(y), 10) and v.min() >= 0, "vote dimensions")
    alt = np.where(2 * v.max(axis=1) > v.sum(axis=1), v.argmax(axis=1), y)
    labels, info = judged(raw, "cifar10", y)
    result = {}
    for src, key in [("predictions", "5592"), ("other_predictions", "4070")]:
        x = data(src)
        names = [f"{key}-{j + 1:02}" for j in range(80)]
        for name, truth, source in [
            ("human", alt, dict(votes=int(v.sum()))),
            ("cleanlab", labels, info),
        ]:
            result[f"{name}-{key}"] = pack(names, x, 10, y, truth, np.zeros(len(y), bool), source)
    return result


def redux(raw):
    sys.path.insert(0, str(HERE.parent / "key_audit"))
    import acquire
    import evaluate
    import screen

    acquire.verify(raw)
    keys, index, scores, decoded, old, stats = screen.collect(raw)
    lock = json.loads(screen.ORDER.read_bytes())
    check(stats["mismatched_scores"] == 0 and stats["runs"] == lock["runs"], "original grades")
    for name, values in [("index", index), ("item", keys)]:
        check(screen.fingerprint(values) == lock[name + "_sha256"], name)
    for name, arr in [("score", scores), ("decoded", decoded)]:
        check(digest(arr.tobytes()) == lock[name + "_sha256"], name)
    _, wrong, _, primary, _, _ = evaluate.annotations(raw, index, old)
    cols = [i for i, (_, name, _) in enumerate(acquire.MODELS) if name in lock["targets"]]
    names = [acquire.MODELS[i][1] for i in cols]
    check(names == lock["targets"] and len(cols) == 42, "targets")
    labels = old.copy()
    drop = wrong.copy()
    for i in np.flatnonzero(wrong):
        if len(primary[i]) == 1:
            labels[i] = primary[i][0]
            drop[i] = False
    x = decoded[:, cols].copy()
    x[x == 4] = -1
    record = pack(names, x, 4, old, labels, drop, {"wrong_groundtruth": int(wrong.sum())})
    prior = json.loads((HERE.parent / "rekey/report.json").read_bytes())["redux-5"]["hits"]
    check(
        record["hits"] == prior["corrected"]
        and record["panel"]["fixed"] == prior["remove_edits"]
        and record["original"] == prior["original"],
        "prior counts",
    )
    return record


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    for flag in ("raw", "pred", "cifar", "mmlu"):
        p.add_argument("--" + flag, type=Path, required=True)
    p.add_argument("--create", action="store_true")
    opt = p.parse_args()
    verify(opt.raw)
    result = {"mnist": digits(opt.raw, opt.pred)}
    result.update(vision(opt.raw, opt.cifar))
    result["redux"] = redux(opt.mmlu)
    save("panels", result, opt.create)
