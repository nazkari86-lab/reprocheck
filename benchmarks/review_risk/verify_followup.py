"""Check every prefix using floating-point binomial CDFs, plus a private-table dry run."""

import csv
import json
import random
import tempfile
from pathlib import Path

import numpy as np
from continue_review import run
from scipy.stats import binom

from reprocheck.review_draw import check_review, draw_review

ROOT = Path(__file__).resolve().parent


def require(condition, message):
    if not condition:
        raise ValueError(message)


def private():
    with tempfile.TemporaryDirectory() as tmp:
        folder, queue = Path(tmp) / "sample", Path(tmp) / "next.csv"
        scores = ROOT.parents[1] / "examples/review.csv"
        receipt = draw_review(scores, 3, "Synthetic exclusions", folder, None, "global")
        review = folder / "review.csv"
        ids = list(csv.reader(review.read_text().splitlines()))[1:]
        review.write_text("item_id,exclude\n" + "".join(f"{v},0\n" for v, _ in ids))
        digest = receipt["plan_sha256"]
        sha = check_review(scores, folder, digest)["review_sha256"]
        args = (scores, folder, digest, sha, ["A", "B"], queue)
        first = run(*args)
        require(first["decision"] == "unresolved", "premature")
        lines = queue.read_text().splitlines()
        queue.write_text("\n".join([lines[0], *[v + "0" for v in lines[1:]]]))
        require(run(*args)["decision"] == "reject", "complete review")
        queue.write_text("\n".join(lines[:-1]))
        for case in (args, (*args[:3], "bogus", *args[4:])):
            try:
                run(*case)
            except ValueError:
                continue
            raise ValueError("missing row or changed review accepted")


def check():
    fixture = json.loads((ROOT / "fixture.json").read_text())
    data = json.loads((ROOT / "followup.json").read_text())
    matrix = np.array(
        [[int(v) for v in f"{int(s, 16):05653b}"[::-1]] for s in fixture["columns"]]
    ).T
    sampled = np.zeros(len(matrix), dtype=bool)
    sampled[random.Random(340000).sample(np.flatnonzero(np.ptp(matrix, axis=1)).tolist(), 283)] = (
        True
    )
    flags = np.zeros(len(matrix), dtype=bool)
    flags[fixture["policies"]["wrong_groundtruth"]] = True

    def reject(a, b):
        return 2 * binom.cdf(np.minimum(a, b), a + b, 0.5) <= 0.05

    def prefix(v):
        return np.r_[0, np.cumsum(v)]

    checks = 0
    for r in data["cases"]:
        i, j = r["models"]
        gap = matrix[:, i] - matrix[:, j]
        seen = sampled & ~flags
        a = np.count_nonzero(seen & (gap == 1))
        b = np.count_nonzero(seen & (gap == -1))
        ids = np.flatnonzero(~sampled & (gap != 0))
        require(len(ids) == r["all"], "support")
        x, y = a + (gap[ids] == 1).sum(), b + (gap[ids] == -1).sum()
        sign = 1 if (x >= y) == bool(reject(x, y)) else -1
        for name, idx in (
            ("index", ids),
            ("targeted", ids[np.argsort(gap[ids] != sign, kind="stable")]),
        ):
            keep, drop = ~flags[idx], flags[idx]
            pos, neg = gap[idx] == 1, gap[idx] == -1
            lo_x, hi_x = a + prefix(pos & keep), x - prefix(pos & drop)
            lo_y, hi_y = b + prefix(neg & keep), y - prefix(neg & drop)
            always_reject = ((lo_x > hi_y) & reject(lo_x, hi_y)) | (
                (lo_y > hi_x) & reject(hi_x, lo_y)
            )
            always_retain = ~(reject(lo_x, hi_y) | reject(hi_x, lo_y))
            safe = always_reject | always_retain
            require(
                np.array_equal(safe, np.arange(len(idx) + 1) >= r[name]), "first stopping point"
            )
            require(np.all(always_reject[safe] == r["final"]), "decision")
            checks += len(safe)
    print("PASS", checks, "prefixes for", len(data["cases"]), "pairs")


if __name__ == "__main__":
    private()
    check()
