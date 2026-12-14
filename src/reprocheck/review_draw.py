"""Draw one fixed sample, then certify only a complete review of that sample."""

from __future__ import annotations

import csv
import hashlib
import io
import json
import re
import secrets
from pathlib import Path

from .review_risk import MODES, Evidence, certify, mask


def _digest(raw: bytes) -> str:
    return hashlib.sha256(raw).hexdigest()


def _matrix(raw: bytes) -> tuple[list[str], list[str], Evidence]:
    rows = csv.reader(io.StringIO(raw.decode("utf-8-sig"), newline=""), strict=True)
    head = next(rows, [])
    names = head[1:]
    if (
        head[:1] != ["item_id"]
        or not 2 <= len(names) <= 128
        or len(set(head)) != len(head)
        or any(not v or v.strip() != v for v in names)
    ):
        raise ValueError("expected item_id and 2 to 128 distinct system names")
    items: dict[str, int] = {}
    columns = [0] * len(names)
    for i, row in enumerate(rows):
        if (
            len(row) != len(head)
            or not re.fullmatch(r"[\w][\w.:/-]{0,127}", row[0])
            or row[0] in items
            or i >= 20000
            or any(v not in ("0", "1") for v in row[1:])
        ):
            raise ValueError("expected <=20000 unique item IDs and binary scores")
        items[row[0]] = i
        for j, value in enumerate(row[1:]):
            if value == "1":
                columns[j] |= 1 << i
    return list(items), names, Evidence.from_columns(columns)


def draw_review(
    scores: Path, budget: int, policy: str, folder: Path, priority: Path | None, method: str
) -> dict[str, object]:
    raw = scores.read_bytes()
    ids, _, table = _matrix(raw)
    eligible = [i for i in range(len(ids)) if table.eligible & (1 << i)]
    fixed = priority.read_text(encoding="utf-8").splitlines() if priority else []
    if not policy.strip() or not len(fixed) < budget <= len(eligible):
        raise ValueError("need a policy and prefix size < budget <= disagreement count")
    chosen = set(fixed)
    pool = [i for i in eligible if ids[i] not in chosen]
    if len(eligible) - len(pool) != len(fixed):
        raise ValueError("each priority ID must be distinct and eligible")
    rng = secrets.SystemRandom()
    sample = [ids[i] for i in rng.sample(pool, budget - len(fixed))]
    plan = {
        "format": "reprocheck.review.v1",
        "scores_sha256": _digest(raw),
        "policy": policy,
        "method": method,
        "prefix": fixed,
        "sample": sample,
    }
    blob = (json.dumps(plan, sort_keys=True, ensure_ascii=False) + "\n").encode()
    folder.mkdir(parents=True, exist_ok=False)
    (folder / "plan.json").write_bytes(blob)
    review = fixed + sample
    rng.shuffle(review)
    with (folder / "review.csv").open("x", encoding="utf-8", newline="") as handle:
        writer = csv.writer(handle)
        writer.writerow(["item_id", "exclude"])
        writer.writerows((item, "") for item in review)
    return {
        "plan_sha256": _digest(blob),
        "eligible": len(eligible),
        "prefix": len(fixed),
        "sample": len(sample),
        "instruction": "Save this hash independently before review. Do not redraw or stop early.",
    }


def check_review(scores: Path, folder: Path, expected: str) -> dict[str, object]:
    blob = (folder / "plan.json").read_bytes()
    if _digest(blob) != expected:
        raise ValueError("plan differs from trusted digest")
    plan = json.loads(blob)
    raw = scores.read_bytes()
    if (
        not isinstance(plan, dict)
        or plan.get("format") != "reprocheck.review.v1"
        or plan.get("method") not in ("global", "joint")
        or _digest(raw) != plan.get("scores_sha256")
        or not isinstance(plan.get("policy"), str)
        or not plan["policy"].strip()
    ):
        raise ValueError("invalid plan or changed scores")
    ids, names, table = _matrix(raw)
    by_id = {v: i for i, v in enumerate(ids)}

    def resolve(values: object) -> int:
        if not isinstance(values, list) or any(
            not isinstance(v, str) or v not in by_id for v in values
        ):
            raise ValueError("invalid planned IDs")
        bits = mask(by_id[v] for v in values)
        if bits.bit_count() != len(values) or bits & ~table.eligible:
            raise ValueError("duplicate or ineligible planned IDs")
        return bits

    prefix, draw = resolve(plan.get("prefix")), resolve(plan.get("sample"))
    if not draw or prefix & draw:
        raise ValueError("empty or overlapping draw")
    labels = (folder / "review.csv").read_bytes()
    rows = csv.reader(io.StringIO(labels.decode("utf-8-sig"), newline=""), strict=True)
    if next(rows, []) != ["item_id", "exclude"]:
        raise ValueError("expected item_id,exclude")
    seen = excluded = 0
    for row in rows:
        if len(row) != 2 or row[0] not in by_id or row[1] not in ("0", "1"):
            raise ValueError("every reviewed ID needs a binary exclusion label")
        bit = 1 << by_id[row[0]]
        if seen & bit:
            raise ValueError("repeated review")
        seen |= bit
        if row[1] == "1":
            excluded |= bit
    if seen != (prefix | draw):
        raise ValueError("reviewed IDs must match the entire frozen plan")
    frame = table.eligible & ~prefix
    joint = plan["method"] == "joint"
    result = certify(table, frame, prefix, draw, excluded, joint=joint)
    return {
        "plan_sha256": expected,
        "review_sha256": _digest(labels),
        "policy": plan["policy"],
        "method": plan["method"],
        "scope": "Agreement with full exclusion review, conditional on a fixed policy, honest "
        "one-shot random draw and accurate labels. Unanimous rows outside scope.",
        "audit_risk": (
            "1/20 simultaneous. Total 1/40 plus 1/(80*m) per direction for m pairs."
            if joint
            else "1/20 simultaneous, one total cap"
        ),
        "test_level": "1/20, two-sided exact McNemar and Holm over all pairs",
        "legend": "null unresolved, tests 1 reject / 0 retain, sign 1 left / -1 right / 0 tie",
        "eligible": table.eligible.bit_count(),
        "prefix": prefix.bit_count(),
        "sample": draw.bit_count(),
        "prefix_hits": (excluded & prefix).bit_count(),
        "sample_hits": (excluded & draw).bit_count(),
        "residual_cap": result.residual,
        "certified": {mode: len(table.pairs) - result.outcomes[mode].count(None) for mode in MODES},
        "pairs": [
            {
                "systems": [names[i], names[j]],
                "current_discordance": result.counts[k],
                "further_deletion_caps": result.caps[k],
                **{mode: result.outcomes[mode][k] for mode in MODES},
            }
            for k, (i, j) in enumerate(table.pairs)
        ],
    }
