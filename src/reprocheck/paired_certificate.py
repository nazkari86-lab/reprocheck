"""Authenticated disclosure of a minimum set of paired outcomes."""

from __future__ import annotations

import csv
import hashlib
import json
import re
import secrets
import tempfile
from pathlib import Path
from typing import Any

from .certificate import digest_payload
from .paired import MAX_ITEMS, Cells, Margins, significance_level
from .paired_missing import PartialPairs

ANCHOR = "reprocheck.paired-anchor.v1"
WITNESS = "reprocheck.paired-witness.v1"


def _rows(path: Path, fields: set[str]) -> dict[str, dict[str, str]]:
    rows: dict[str, dict[str, str]] = {}
    with path.open(encoding="utf-8-sig", newline="") as f:
        reader = csv.DictReader(f, strict=True)
        names = reader.fieldnames or []
        keys = {"item_id", "sample_id"} & set(names)
        if len(keys) != 1 or len(set(names)) != len(names) or not fields.issubset(names):
            raise ValueError(f"{path.name}: need one item_id or sample_id and {sorted(fields)}")
        key = keys.pop()
        for row in reader:
            if None in row or any(not row[k] or not row[k].strip() for k in fields | {key}):
                raise ValueError(f"{path.name}: malformed or incomplete row")
            if row[key] in rows:
                raise ValueError(f"{path.name}: duplicate item identifier")
            rows[row[key]] = row
            if len(rows) > MAX_ITEMS:
                raise ValueError(f"more than {MAX_ITEMS} items")
    if not rows:
        raise ValueError("no test items")
    return rows


def read_partial(path: Path) -> PartialPairs:
    rows = _rows(path, {"correct_a", "correct_b"})
    decode = {"0": 0, "1": 1, "?": None}
    try:
        return PartialPairs.from_rows(
            (decode[r["correct_a"]], decode[r["correct_b"]]) for r in rows.values()
        )
    except KeyError as error:
        raise ValueError("use 0, 1 or ? for unscored items") from error


def load_outcomes(scores: Path | None, left: Path | None, right: Path | None) -> bytes:
    if scores is not None and left is None and right is None:
        data = _rows(scores, {"correct_a", "correct_b"})
        codes = bytearray()
        for key in sorted(data):
            a, b = data[key]["correct_a"], data[key]["correct_b"]
            if a not in ("0", "1") or b not in ("0", "1"):
                raise ValueError("each correctness value must be 0 or 1")
            codes.append(2 * int(a) + int(b))
        return bytes(codes)
    if left is None or right is None or scores is not None:
        raise ValueError("supply --scores or both --left and --right")
    a_rows = _rows(left, {"y_true", "y_pred"})
    b_rows = _rows(right, {"y_true", "y_pred"})
    if a_rows.keys() != b_rows.keys():
        raise ValueError("the two prediction files have different item sets")
    pairs = bytearray()
    for key in sorted(a_rows):
        first, second = a_rows[key], b_rows[key]
        if first["y_true"] != second["y_true"]:
            raise ValueError("conflicting true labels for a shared item")
        pairs.append(
            2 * (first["y_true"] == first["y_pred"]) + (second["y_true"] == second["y_pred"])
        )
    return bytes(pairs)


def _leaf(index: int, code: int, nonce: bytes) -> bytes:
    return hashlib.sha256(b"\x00" + index.to_bytes(4, "big") + bytes([code]) + nonce).digest()


def _node(left: bytes, right: bytes) -> bytes:
    return hashlib.sha256(b"\x01" + left + right).digest()


def _commit(codes: bytes, selected: set[int]) -> tuple[str, list[list], list[str]]:
    opened, frontier, level = [], [], []
    for i, code in enumerate(codes):
        nonce = secrets.token_bytes(16)
        level.append(_leaf(i, code, nonce))
        if i in selected:
            opened.append([i, code, nonce.hex()])
    # Frontier only contains siblings which are absent from the opened paths.
    # An unpaired last node is carried into the next level unchanged.
    while len(level) > 1:
        for i in sorted(selected):
            sibling = i ^ 1
            if sibling < len(level) and sibling not in selected:
                frontier.append(level[sibling].hex())
        selected = {i // 2 for i in selected}
        parents = [_node(level[i], level[i + 1]) for i in range(0, len(level) - 1, 2)]
        if len(level) % 2:
            parents.append(level[-1])
        level = parents
    return level[0].hex(), opened, frontier


def _hex(value: object, size: int) -> bytes:
    if not isinstance(value, str) or not re.fullmatch(f"[0-9a-f]{{{size * 2}}}", value):
        raise ValueError("malformed proof digest or nonce")
    return bytes.fromhex(value)


def _authenticate(n: int, root: str, opened: list, frontier: list) -> Cells:
    known: dict[int, bytes] = {}
    counts = [0, 0, 0, 0]
    previous = -1
    for row in opened:
        if not isinstance(row, list) or len(row) != 3:
            raise ValueError("malformed opening")
        i, code, nonce = row
        if (
            type(i) is not int
            or not previous < i < n
            or type(code) is not int
            or code not in range(4)
        ):
            raise ValueError("invalid or duplicate row")
        previous = i
        counts[code] += 1
        known[i] = _leaf(i, code, _hex(nonce, 16))

    cursor = 0
    while n > 1 and known:
        for i in sorted(known):
            sibling = i ^ 1
            if sibling < n and sibling not in known:
                if cursor >= len(frontier):
                    raise ValueError("missing sibling digest")
                known[sibling] = _hex(frontier[cursor], 32)
                cursor += 1
        known = {
            i // 2: _node(v, known[i + 1]) if i + 1 < n else v
            for i, v in known.items()
            if i % 2 == 0
        }
        n = (n + 1) // 2
    if cursor != len(frontier) or (known and known[0].hex() != root):
        raise ValueError("proof does not match the trusted root")
    return counts[0], counts[1], counts[2], counts[3]


def check_anchor(anchor: dict) -> Margins:
    fields = {"schema_version", "n", "a", "b", "alpha", "context", "root", "certificate_sha256"}
    if isinstance(anchor, dict) and "audit_sha256" in anchor:
        fields.add("audit_sha256")
        refs = anchor["audit_sha256"]
        if not isinstance(refs, list) or len(refs) != 2:
            raise ValueError("expected both linked audit checksums")
        for checksum in refs:
            _hex(checksum, 32)
    if not isinstance(anchor, dict) or set(anchor) != fields or anchor["schema_version"] != ANCHOR:
        raise ValueError("invalid paired anchor")
    context = anchor["context"]
    if not isinstance(context, str) or not context.strip() or len(context) > 512:
        raise ValueError("supply a comparison context of 1 to 512 characters")
    _hex(anchor["root"], 32)
    significance_level(anchor["alpha"])
    if digest_payload(anchor) != anchor["certificate_sha256"]:
        raise ValueError("anchor checksum mismatch")
    return Margins(anchor["n"], anchor["a"], anchor["b"])


def issue(
    codes: bytes, alpha: str, context: str, audit_refs: list[str] | None = None
) -> tuple[dict, dict]:
    if any(code > 3 for code in codes):
        raise ValueError("invalid paired outcome")
    both = codes.count(3)
    margins = Margins(len(codes), codes.count(2) + both, codes.count(1) + both)
    cut = margins.threshold(significance_level(alpha))
    reject = both >= cut
    cell, cost = margins.minimum(cut, reject)
    selected = [i for i, x in enumerate(codes) if x == cell][:cost]
    root, opened, frontier = _commit(codes, set(selected))
    anchor: dict[str, Any] = {
        "schema_version": ANCHOR,
        "n": margins.n,
        "a": margins.a,
        "b": margins.b,
        "alpha": alpha,
        "context": context,
        "root": root,
    }
    if audit_refs is not None:
        anchor["audit_sha256"] = audit_refs
    anchor["certificate_sha256"] = digest_payload(anchor)
    check_anchor(anchor)
    witness = {
        "schema_version": WITNESS,
        "anchor_sha256": anchor["certificate_sha256"],
        "decision": "reject" if reject else "retain",
        "rows": opened,
        "frontier": frontier,
    }
    return anchor, witness


def summarize(margins: Margins, alpha: str, seen: Cells = (0, 0, 0, 0)) -> dict:
    cut = margins.threshold(significance_level(alpha))
    low, high = margins.bounds(seen)
    return {
        "decision": margins.decide(cut, seen),
        "overlap": [low, high],
        "p_min": float(margins.p(high)),
        "p_max": float(margins.p(low)),
        "min_p_table": margins.table(high),
        "max_p_table": margins.table(low),
        "rejection_threshold": cut,
    }


def verify_linked_audits(anchor: dict, paths: list[Path]) -> None:
    from .certificate import verify_certificate_file

    m = check_anchor(anchor)
    if "audit_sha256" not in anchor:
        raise ValueError("this anchor has no linked audits")
    for index, (path, correct) in enumerate(zip(paths, (m.a, m.b), strict=True)):
        if verify_certificate_file(path):
            raise ValueError(f"{path.name}: invalid audit certificate")
        item = json.loads(path.read_text(encoding="utf-8"))
        if item.get("certificate_sha256") != anchor["audit_sha256"][index]:
            raise ValueError(f"{path.name}: audit digest does not match comparison")
        evidence = item.get("metric_evidence", {}).get("accuracy", {})
        claims = [c for c in item.get("claims", []) if c["claim"]["metric"] == "accuracy"]
        if (
            item.get("status") != "passed"
            or evidence.get("sample_count") != m.n
            or evidence.get("value") != correct / m.n
            or len(claims) != 1
            or claims[0]["status"] != "verified"
            or claims[0]["observed"] != correct / m.n
        ):
            raise ValueError(f"{path.name}: incompatible accuracy evidence")


def verify(anchor: dict, witness: dict) -> dict:
    margins = check_anchor(anchor)
    if (
        not isinstance(witness, dict)
        or set(witness) != {"schema_version", "anchor_sha256", "decision", "rows", "frontier"}
        or witness["schema_version"] != WITNESS
        or witness["anchor_sha256"] != anchor["certificate_sha256"]
        or not isinstance(witness["rows"], list)
        or not isinstance(witness["frontier"], list)
    ):
        raise ValueError("invalid witness or wrong anchor")
    seen = _authenticate(margins.n, anchor["root"], witness["rows"], witness["frontier"])
    result = summarize(margins, anchor["alpha"], seen)
    if result["decision"] == "undetermined" or result["decision"] != witness["decision"]:
        raise ValueError("opened rows do not certify the claimed decision")
    _, cost = margins.minimum(result["rejection_threshold"], result["decision"] == "reject")
    if cost != sum(seen):
        raise ValueError("witness has redundant rows")
    return {
        "context": anchor["context"],
        "n": margins.n,
        "correct_a": margins.a,
        "correct_b": margins.b,
        "alpha": anchor["alpha"],
        "minimum_rows": cost,
        "opened_cells": seen,
        "margins_only": summarize(margins, anchor["alpha"]),
        "certified": result,
    }


def audit_inputs(
    codes: bytes, left: Path | None, right: Path | None, reports: list[Path] | None
) -> list[dict]:
    from .audit import run_audit

    if reports is None:
        return []
    if left is None or right is None:
        raise ValueError("--reports requires --left and --right prediction files")
    audits = []
    for i, (report, predictions) in enumerate(zip(reports, (left, right), strict=True)):
        audit = run_audit(report_path=report, predictions_path=predictions)
        claims = [c for c in audit.claims if c.claim.metric == "accuracy"]
        observed = sum((code >> (1 - i)) & 1 for code in codes) / len(codes)
        if (
            audit.status != "passed"
            or len(claims) != 1
            or claims[0].status != "verified"
            or claims[0].observed != observed
        ):
            raise ValueError(f"{report.name}: require a passing audit with one verified accuracy")
        audits.append(audit.to_dict())
    return audits


def write_bundle(
    directory: Path, codes: bytes, alpha: str, context: str, audits: list[dict] | None = None
) -> dict:
    from .paired_render import render_comparison

    references = [audit["certificate_sha256"] for audit in audits] if audits else None
    anchor, witness = issue(codes, alpha, context, references)
    result = verify(anchor, witness)
    directory.parent.mkdir(exist_ok=True, parents=True)
    if directory.exists():
        raise ValueError("choose a new directory for the comparison")
    with tempfile.TemporaryDirectory(dir=directory.parent) as tmp:
        staging = Path(tmp) / "bundle"
        staging.mkdir()
        files = {"anchor": anchor, "witness": witness, "review": result}
        if audits:
            files.update({"audit-a": audits[0], "audit-b": audits[1]})
        for name, data in files.items():
            (staging / f"{name}.json").write_text(
                json.dumps(data, indent=2, ensure_ascii=False) + "\n", encoding="utf-8"
            )
        (staging / "review.html").write_text(render_comparison(anchor, witness), encoding="utf-8")
        staging.rename(directory)
    return result
