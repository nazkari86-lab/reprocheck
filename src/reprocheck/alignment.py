"""Check submitted prediction rows against independently supplied test labels."""

from __future__ import annotations

from collections import Counter
from decimal import Decimal, InvalidOperation
from pathlib import Path
from typing import Any

from .leakage import _read_csv


def audit_prediction_alignment(
    test_path: Path,
    predictions_path: Path,
    *,
    label_column: str | None,
    identity_columns: list[str] | None,
    task: str,
) -> dict[str, Any]:
    """Compare unique keys and truth values without assuming identical row order.

    A verified result establishes linkage to the supplied test file only. It
    cannot establish who generated predictions or how the test set was selected.
    """
    test, test_fields = _read_csv(test_path)
    predictions, prediction_fields = _read_csv(predictions_path)
    common = set(test_fields) & set(prediction_fields)
    if label_column is None:
        labels = [name for name in ("label", "target", "y_true") if name in test_fields]
        label = labels[0] if len(labels) == 1 else None
    else:
        label = label_column

    keys = [name for name in ("id", "item_id") if name in common and name != label]
    if keys:
        method = "shared_id"
    elif identity_columns:
        keys = list(identity_columns)
        method = "explicit_identity"
    else:
        method = "no_shared_key"

    result: dict[str, Any] = {
        "status": "inconclusive",
        "method": method,
        "key_columns": keys,
        "label_column": label,
        "test_rows": len(test),
        "prediction_rows": len(predictions),
        "scope": "Submitted prediction truth and keys versus the supplied test file",
    }
    issues: list[str] = []
    if len(test) != len(predictions):
        issues.append("row_count_mismatch")

    usable_keys = (
        bool(keys)
        and len(set(keys)) == len(keys)
        and all(key in common and key not in {label, "y_true", "y_pred", "y_score"} for key in keys)
    )
    if not usable_keys:
        issues.append("no_usable_shared_key")

    has_truth = label is not None and label in test_fields and "y_true" in prediction_fields
    if not has_truth:
        issues.append("no_unambiguous_test_label")
    else:
        assert label is not None
        missing_truth = sum(not row[label].strip() for row in test)
        missing_truth += sum(not row["y_true"].strip() for row in predictions)
        result["missing_truth_values"] = missing_truth
        if missing_truth:
            issues.append("missing_truth")

    if usable_keys:
        test_keys = [tuple(row[key] for key in keys) for row in test]
        prediction_keys = [tuple(row[key] for key in keys) for row in predictions]
        test_counts = Counter(key for key in test_keys if all(part.strip() for part in key))
        prediction_counts = Counter(
            key for key in prediction_keys if all(part.strip() for part in key)
        )
        counts = {
            "missing_test_keys": len(test_keys) - sum(test_counts.values()),
            "missing_prediction_keys": len(prediction_keys) - sum(prediction_counts.values()),
            "duplicate_test_keys": sum(count - 1 for count in test_counts.values()),
            "duplicate_prediction_keys": sum(count - 1 for count in prediction_counts.values()),
            "test_only_keys": len(test_counts.keys() - prediction_counts.keys()),
            "prediction_only_keys": len(prediction_counts.keys() - test_counts.keys()),
        }
        result.update(counts)
        for name, count in counts.items():
            if count:
                issues.append(name)
        unique_keys = {
            key
            for key in test_counts.keys() & prediction_counts.keys()
            if test_counts[key] == prediction_counts[key] == 1
        }
        result["uniquely_matched_rows"] = len(unique_keys)
        if has_truth:
            assert label is not None
            truth_by_key = {
                key: row[label] for key, row in zip(test_keys, test) if key in unique_keys
            }
            conflicts = sum(
                not _same_truth(truth_by_key[key], row["y_true"], task)
                for key, row in zip(prediction_keys, predictions)
                if key in unique_keys and truth_by_key[key].strip() and row["y_true"].strip()
            )
            result["truth_conflicts"] = conflicts
            if conflicts:
                issues.append("truth_conflict")

    inconclusive = {"no_usable_shared_key", "no_unambiguous_test_label"}
    if any(issue not in inconclusive for issue in issues):
        result["status"] = "mismatch"
    elif not issues:
        result["status"] = "verified"
    result["issues"] = issues
    return result


def _same_truth(test_value: str, prediction_value: str, task: str) -> bool:
    if task != "regression":
        return test_value == prediction_value
    try:
        left, right = Decimal(test_value), Decimal(prediction_value)
        return left.is_finite() and right.is_finite() and left == right
    except InvalidOperation:
        return False
