"""Continue one reviewed comparison until no remaining exclusion can change its test."""

import argparse
import csv
import hashlib
import io
import json
from pathlib import Path

from followup import endpoints, mask, order
from reprocheck.review_draw import _matrix, check_review


def run(scores, folder, sha256, review_sha256, pair, queue):
    report = check_review(scores, folder, sha256)
    raw = scores.read_bytes()
    plan = (folder / "plan.json").read_bytes()
    labels = (folder / "review.csv").read_bytes()
    if (
        hashlib.sha256(plan).hexdigest() != sha256
        or hashlib.sha256(labels).hexdigest() != review_sha256
        or report["review_sha256"] != review_sha256
        or hashlib.sha256(raw).hexdigest() != json.loads(plan)["scores_sha256"]
    ):
        raise ValueError("changed plan, scores or initial review")
    ids, names, table = _matrix(raw)
    if len(set(pair)) != 2 or not set(pair).issubset(names):
        raise ValueError("choose two distinct columns from the original scores")
    i, j = sorted(names.index(v) for v in pair)
    left, right = table.sides[table.pairs.index((i, j))]
    original = {item: k for k, item in enumerate(ids)}
    records = list(csv.reader(io.StringIO(labels.decode("utf-8-sig"), newline="")))[1:]
    seen = mask(original[item] for item, _ in records)
    bad = mask(original[item] for item, value in records if value == "1")
    x, y = left & ~seen, right & ~seen
    a, b = (left & ~bad).bit_count(), (right & ~bad).bit_count()
    todo = order(x, y, a, b)
    if not queue.exists():
        with queue.open("x", newline="", encoding="utf-8") as handle:
            writer = csv.writer(handle)
            writer.writerow(["item_id", "exclude"])
            writer.writerows((ids[k], "") for k in todo)
    contents = queue.read_bytes()
    rows = csv.reader(io.StringIO(contents.decode("utf-8-sig"), newline=""), strict=True)
    if next(rows, []) != ["item_id", "exclude"]:
        raise ValueError("wrong continuation header")
    checked = excluded = 0
    for k, row in zip(todo, rows, strict=True):
        if len(row) != 2 or row[0] != ids[k] or row[1] not in ("", "0", "1"):
            raise ValueError("continuation must match the frozen order with blank/0/1 labels")
        if row[1]:
            checked |= 1 << k
        if row[1] == "1":
            excluded |= 1 << k
    a -= (x & excluded).bit_count()
    b -= (y & excluded).bit_count()
    limits = endpoints(a, b, (x & ~checked).bit_count(), (y & ~checked).bit_count(), 1)
    return {
        "systems": [names[i], names[j]],
        "policy": report["policy"],
        "scope": "One individual exact two-sided McNemar decision at .05 under all remaining "
        "exclusions. No Holm or direction claim. Assumes all reviewed labels are correct.",
        "queue_sha256": hashlib.sha256(contents).hexdigest(),
        "additional_checked": checked.bit_count(),
        "queue_size": len(todo),
        "current_counts": [a, b],
        "decision": "unresolved"
        if limits[0] != limits[1]
        else ("reject" if limits[0] else "retain"),
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--scores", type=Path, required=True)
    parser.add_argument("--folder", type=Path, required=True)
    parser.add_argument("--sha256", required=True)
    parser.add_argument("--review-sha256", required=True)
    parser.add_argument("--pair", nargs=2, required=True)
    parser.add_argument("--queue", type=Path, required=True)
    try:
        print(json.dumps(run(**vars(parser.parse_args())), indent=2))
    except (ValueError, OSError, csv.Error) as error:
        parser.error(str(error))
