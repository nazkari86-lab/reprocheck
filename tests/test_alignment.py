import json
from pathlib import Path

import pytest

from reprocheck.alignment import audit_prediction_alignment
from reprocheck.audit import run_audit
from reprocheck.certificate import verify_certificate_file
from reprocheck.guidance import build_audit_guide


def _inputs(root: Path, test: str, predictions: str) -> tuple[Path, Path, Path]:
    report = root / "report.md"
    report.write_text("Accuracy: 100%\n", encoding="utf-8")
    test_path = root / "test.csv"
    test_path.write_text(test, encoding="utf-8")
    predictions_path = root / "predictions.csv"
    predictions_path.write_text(predictions, encoding="utf-8")
    return report, test_path, predictions_path


def _train(root: Path) -> Path:
    path = root / "train.csv"
    path.write_text("id,label\ntrain,A\n", encoding="utf-8")
    return path


def test_shuffled_keyed_predictions_are_verified_and_certified(tmp_path: Path):
    report, test, predictions = _inputs(
        tmp_path,
        "id,label\n1,A\n2,B\n",
        "id,y_true,y_pred\n2,B,B\n1,A,A\n",
    )
    result = run_audit(
        report_path=report,
        train_path=_train(tmp_path),
        test_path=test,
        predictions_path=predictions,
    )
    alignment = result.parameters["prediction_alignment"]
    assert result.status == "passed"
    assert alignment["status"] == "verified"
    assert alignment["key_columns"] == ["id"]
    assert alignment["uniquely_matched_rows"] == 2
    assert alignment["truth_conflicts"] == 0
    certificate = tmp_path / "certificate.json"
    certificate.write_text(json.dumps(result.to_dict()), encoding="utf-8")
    assert verify_certificate_file(certificate, tmp_path) == []


@pytest.mark.parametrize(
    ("test_rows", "prediction_rows", "issue"),
    [
        ("1,A\n2,B\n", "1,A,A\n", "row_count_mismatch"),
        ("1,A\n2,B\n", "1,A,A\n3,B,B\n", "test_only_keys"),
        ("1,A\n2,B\n", "1,A,A\n3,B,B\n", "prediction_only_keys"),
        ("1,A\n1,B\n", "1,A,A\n2,B,B\n", "duplicate_test_keys"),
        ("1,A\n2,B\n", "1,A,A\n1,B,B\n", "duplicate_prediction_keys"),
        ("1,A\n,B\n", "1,A,A\n2,B,B\n", "missing_test_keys"),
        ("1,A\n2,B\n", "1,A,A\n,B,B\n", "missing_prediction_keys"),
        ("1,A\n2,B\n", "1,B,B\n2,B,B\n", "truth_conflict"),
        ("1,A\n2,\n", "1,A,A\n2,B,B\n", "missing_truth"),
    ],
)
def test_contradictions_require_review(
    tmp_path: Path, test_rows: str, prediction_rows: str, issue: str
):
    report, test, predictions = _inputs(
        tmp_path, "id,label\n" + test_rows, "id,y_true,y_pred\n" + prediction_rows
    )
    result = run_audit(
        report_path=report,
        train_path=_train(tmp_path),
        test_path=test,
        predictions_path=predictions,
        label_column="label",
    )
    alignment = result.parameters["prediction_alignment"]
    assert alignment["status"] == "mismatch"
    assert issue in alignment["issues"]
    assert result.status == "needs_review"
    assert any(f["code"] == "prediction_alignment_mismatch" for f in result.findings)
    assert "align_predictions" in {a["id"] for a in build_audit_guide(result)["actions"]}


def test_no_shared_identity_is_inconclusive_even_when_labels_match_in_order(tmp_path: Path):
    report, test, predictions = _inputs(
        tmp_path, "id,label\n1,A\n2,B\n", "y_true,y_pred\nA,A\nB,B\n"
    )
    result = run_audit(
        report_path=report,
        train_path=_train(tmp_path),
        test_path=test,
        predictions_path=predictions,
    )
    assert result.status == "needs_review"
    assert result.parameters["prediction_alignment"]["status"] == "inconclusive"
    assert result.findings[0]["code"] == "prediction_alignment_inconclusive"
    assert run_audit(report_path=report, predictions_path=predictions).status == "passed"


def test_composite_identity_and_regression_truth(tmp_path: Path):
    _, test, predictions = _inputs(
        tmp_path,
        "region,number,value\nA,1,1.00\nB,1,2.5\n",
        "region,number,y_true,y_pred\nB,1,2.50,2.4\nA,1,1,1\n",
    )
    alignment = audit_prediction_alignment(
        test,
        predictions,
        label_column="value",
        identity_columns=["region", "number"],
        task="regression",
    )
    assert alignment["status"] == "verified"
    predictions.write_text("region,number,y_true,y_pred\nB,1,2.51,2.4\nA,1,1,1\n", encoding="utf-8")
    alignment = audit_prediction_alignment(
        test,
        predictions,
        label_column="value",
        identity_columns=["region", "number"],
        task="regression",
    )
    assert alignment["truth_conflicts"] == 1
    assert alignment["status"] == "mismatch"


@pytest.mark.parametrize("keys", [["missing"], ["label"], ["code", "code"]])
def test_unusable_explicit_keys_are_inconclusive(tmp_path: Path, keys: list[str]):
    _, test, predictions = _inputs(tmp_path, "code,label\n1,A\n", "code,y_true,y_pred\n1,A,A\n")
    result = audit_prediction_alignment(
        test, predictions, label_column="label", identity_columns=keys, task="classification"
    )
    assert result["status"] == "inconclusive"
    assert "no_usable_shared_key" in result["issues"]


def test_missing_or_ambiguous_test_label_is_inconclusive(tmp_path: Path):
    _, test, predictions = _inputs(
        tmp_path, "item_id,label,target\n1,A,A\n", "item_id,y_true,y_pred\n1,A,A\n"
    )
    result = audit_prediction_alignment(
        test, predictions, label_column=None, identity_columns=None, task="classification"
    )
    assert result["status"] == "inconclusive"
    assert "no_unambiguous_test_label" in result["issues"]
    result = audit_prediction_alignment(
        test, predictions, label_column="missing", identity_columns=None, task="classification"
    )
    assert result["status"] == "inconclusive"


def test_shared_id_takes_priority_over_split_identity_columns(tmp_path: Path):
    _, test, predictions = _inputs(
        tmp_path, "id,text,label\n1,alpha,A\n2,beta,B\n", "id,y_true,y_pred\n2,B,B\n1,A,A\n"
    )
    result = audit_prediction_alignment(
        test, predictions, label_column="label", identity_columns=["text"], task="classification"
    )
    assert result["status"] == "verified"
    assert result["method"] == "shared_id"
    assert result["key_columns"] == ["id"]


def test_false_prediction_truth_cannot_verify_claim(tmp_path: Path):
    report, test, predictions = _inputs(
        tmp_path, "id,label\n1,A\n2,B\n", "id,y_true,y_pred\n1,A,A\n2,A,A\n"
    )
    result = run_audit(
        report_path=report,
        train_path=_train(tmp_path),
        test_path=test,
        predictions_path=predictions,
    )
    assert result.status == "needs_review"
    assert "accuracy" not in result.observed_metrics
    assert result.claims[0].status == "no_evidence"
    assert result.parameters["prediction_alignment"]["truth_conflicts"] == 1
    assert result.evidence_graph is not None
    assert any(
        node["kind"] == "metric" and node["attributes"]["name"] == "accuracy"
        for node in result.evidence_graph.nodes
    )
    assert not any(edge["relation"] == "supports" for edge in result.evidence_graph.edges)


def test_misaligned_predictions_do_not_remove_other_reported_evidence(tmp_path: Path):
    report, test, predictions = _inputs(
        tmp_path, "id,label\n1,A\n2,B\n", "id,y_true,y_pred\n1,A,A\n2,A,A\n"
    )
    metrics = tmp_path / "metrics.json"
    metrics.write_text('{"accuracy":1}', encoding="utf-8")
    result = run_audit(
        report_path=report,
        train_path=_train(tmp_path),
        test_path=test,
        predictions_path=predictions,
        metrics_path=metrics,
    )
    assert result.status == "needs_review"
    assert result.claims[0].status == "supported"
    assert result.claims[0].evidence_level == "reported"


@pytest.mark.parametrize("truth", ["not-a-number", "NaN", "Infinity"])
def test_invalid_regression_test_truth_is_a_conflict(tmp_path: Path, truth: str):
    _, test, predictions = _inputs(tmp_path, f"id,label\n1,{truth}\n", "id,y_true,y_pred\n1,1,1\n")
    result = audit_prediction_alignment(
        test, predictions, label_column="label", identity_columns=None, task="regression"
    )
    assert result["status"] == "mismatch"
    assert result["truth_conflicts"] == 1


def test_ambiguous_f1_requires_a_review(tmp_path: Path):
    pred = tmp_path / "pred.csv"
    pred.write_text("y_true,y_pred\n0,0\n0,1\n1,1\n1,1\n")
    report = tmp_path / "report.md"
    report.write_text("F1: 73.33%.")
    result = run_audit(report_path=report, predictions_path=pred)
    assert result.status == "needs_review"
    assert any(f["code"] == "implicit_f1_average" for f in result.findings)
    assert run_audit(report_path=report, predictions_path=pred, average="macro").status == "passed"
    report.write_text("F1: 80%.")
    assert (
        run_audit(report_path=report, predictions_path=pred, positive_label="1").status == "passed"
    )
