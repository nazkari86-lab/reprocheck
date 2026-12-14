"""Authenticated disclosure of a minimum set of paired outcomes."""

from __future__ import annotations

import csv
import json
import tempfile
from pathlib import Path
from typing import Any

from ._openings import _authenticate, _commit, _hex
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
