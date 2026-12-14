"""Independent numerical replay of all series, plus an exact total-cap failure calculation."""

import hashlib
import json
import random
from functools import lru_cache
from math import comb
from pathlib import Path

import numpy as np
from scipy.stats import binom, hypergeom

ROOT = Path(__file__).resolve().parent


def require(value, detail):
    if not value:
        raise ValueError(detail)


@lru_cache(maxsize=None)
def limit(N, n, k, risk):
    # Find the first rejected K, unlike the integer engine's last accepted K.
    low, high = k, N - n + k + 1
    while low < high:
        m = (low + high) // 2
        if hypergeom.logcdf(k, N, m, n) <= -np.log(risk):
            high = m
        else:
            low = m + 1
    return low - 1 - k


def exact_failure(N, n, K, risk):
    # The limiting event is the lower tail at the ACTUAL K, inclusive.
    den = comb(N, n)
    bad = 0
    for k in range(max(0, n - (N - K)), min(n, K) + 1):
        prob = comb(K, k) * comb(N - K, n - k)
        if (bad + prob) * risk > den:
            break
        bad += prob
    require(bad * risk <= den, "failure bound")
    return round(bad / den, 9)


def p(a, b):
    return np.minimum(1.0, 2 * binom.cdf(np.minimum(a, b), a + b, 0.5))


def stepdown(values):
    idx = np.argsort(values)
    out = np.empty_like(idx, dtype=bool)
    out[idx] = np.logical_and.accumulate(values[idx] * np.arange(len(idx), 0, -1) <= 0.05)
    return out


def state(x, y):
    raw = p(x, y)
    return {"individual": raw <= 0.05, "holm": stepdown(raw), "sign": np.sign(x - y)}


def check_series(s, rows, fields, fixture, matrix, protocol):
    i, j = np.triu_indices(matrix.shape[1], 1)
    active = np.ptp(matrix, axis=1) > 0
    flags = np.zeros(len(matrix), dtype=bool)
    flags[fixture["policies"][s["policy"]]] = True
    ranking = np.array(fixture["consensus"])
    ranking = ranking[active[ranking]]
    budget = (s["percent"] * len(matrix) + 99) // 100
    targeted = budget // 4 if s["design"] == "hybrid" else 0
    prefix = ranking[:targeted]
    included = np.ones_like(active) if s["design"] == "all" else active.copy()
    included[prefix] = False
    pool = np.flatnonzero(included).tolist()
    N, n, K = len(pool), budget - targeted, int(flags[included].sum())
    valid = s["design"] != "invalid"
    joint = s["method"] == "joint"
    risk = 40 if joint else 20
    require(N == s["population"] and targeted == s["prefix"] and budget == s["budget"], "design")
    require(len(rows) == s["trials"] == (128 if valid else 1), "replications")

    def counts(subset):
        x = matrix[subset]
        both = x.T @ (1 - x)
        return np.stack((both[i, j], both[j, i])).astype(int)

    base = counts(slice(None))
    original = state(*base)
    truth = state(*counts(~flags))
    invalidated = {m: int((truth[m] != original[m]).sum()) for m in truth}
    changed_certified = {m: 0 for m in truth}
    total = {k: 0 for k in fields}
    prefix_hits = prefix[flags[prefix]]
    fixed = counts(prefix_hits)
    flagged_counts = counts(flags & included)

    for seed, values in enumerate(rows, protocol["seed_start"]):
        draw = np.array(random.Random(seed).sample(pool, n)) if valid else ranking[-n:]
        hits = draw[flags[draw]]
        hit = counts(hits)
        current = base - fixed - hit
        support = base - counts(np.concatenate([prefix, draw]))
        bound = limit(N, n, len(hits), risk)
        caps = np.minimum(support, bound)
        if joint:
            lut = np.array([limit(N, n, k, 80 * len(i)) for k in range(int(hit.max()) + 1)])
            caps = np.minimum(caps, lut[hit])
        x, y = current
        left, right = caps
        low = np.minimum(p(x - left, y), p(x, y - right))
        high = np.maximum(
            p(np.maximum(x - left, np.minimum(x, y)), y),
            p(x, np.maximum(y - right, np.minimum(x, y))),
        )
        endpoints = {
            "individual": (low <= 0.05, high <= 0.05),
            "holm": (stepdown(low), stepdown(high)),
            "sign": (np.sign(x - y - left), np.sign(x - y + right)),
        }
        result = {
            "cap": bound,
            "remaining": K - len(hits),
            "prefix_hits": len(prefix_hits),
            "sample_hits": len(hits),
            "cap_miss": int(bound < K - len(hits)),
            "side_miss": int(np.any(flagged_counts - hit > caps)),
        }
        for m, (lo, hi) in endpoints.items():
            certified = lo == hi
            result[m] = int(certified.sum())
            wrong = certified & (lo != truth[m])
            result[m + "_errors"] = int(wrong.sum())
            result[m + "_miss"] = int(wrong.any())
            changed_certified[m] += int((certified & (truth[m] != original[m])).sum())
        require([result[k] for k in fields] == values, (s["design"], s["policy"], seed, result))
        if seed == protocol["seed_start"]:
            require(result == s["first"], "first trial")
        for key in fields:
            total[key] += result[key]
    require(total == s["sum"], "series totals")
    return {
        "policy": s["policy"],
        "method": s["method"],
        "percent": s["percent"],
        "design": s["design"],
        "true_flags_in_sampling_frame": K,
        "probability_total_cap_miss": exact_failure(N, n, K, risk) if valid else None,
        "changed_from_no_review": invalidated,
        "total_certified_among_changed": changed_certified,
    }


def run():
    def read(name):
        return json.loads((ROOT / (name + ".json")).read_text())

    data, plan, summary, trials = map(read, ("fixture", "protocol", "summary", "trials"))
    scores = np.array(
        [[int(v) for v in f"{int(s, 16):0{data['size']}b}"[::-1]] for s in data["columns"]],
        dtype=np.float64,
    ).T
    require(scores.shape == (5653, 42) and len(summary["series"]) == 48, "wrong shape")
    require(np.count_nonzero(np.ptp(scores, axis=1)) == summary["eligible"], "eligible")
    results = [
        check_series(s, rows, trials["fields"], data, scores, plan)
        for s, rows in zip(summary["series"], trials["series"], strict=True)
    ]
    blob = (json.dumps(results, indent=2, sort_keys=True) + "\n").encode()
    output = ROOT / "crosscheck.json"
    if not output.exists():
        with output.open("xb") as handle:
            handle.write(blob)
    require(output.read_bytes() == blob, "diagnostic mismatch")
    print("MATCH", output.name, hashlib.sha256(blob).hexdigest())
    print("SciPy agreed on all fields for", sum(map(len, trials["series"])), "replays")


if __name__ == "__main__":
    run()
