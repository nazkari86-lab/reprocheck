from __future__ import annotations

from collections.abc import Callable, Mapping
from datetime import UTC, datetime
import math
from pathlib import Path
import re

from .alignment import audit_prediction_alignment
from .certificate import seal_report
from .claims import check_claims, extract_claims
from .documents import extract_document_text
from .detection import detection_evidence
from .evidence_graph import build_evidence_graph
from .evidence import load_metric_evidence, metric_evidence_from_predictions
from .leakage import audit_csv_splits
from .metric_names import AVERAGED_CLASSIFICATION_METRICS, canonical_metric
from .models import AuditReport, MetricObservation
from .notebook import audit_notebook
from .provenance import describe_artifact
from .version import __version__


ProgressCallback = Callable[[str, str, dict[str, object]], None]


def run_audit(
    *,
    report_path: Path,
    report_selector: str | None = None,
    notebook_path: Path | None = None,
    metrics_path: Path | None = None,
    metrics_selector: str | None = None,
    detections_path: Path | None = None,
    predictions_path: Path | None = None,
    train_path: Path | None = None,
    test_path: Path | None = None,
    label_column: str | None = None,
    group_column: str | None = None,
    identity_columns: list[str] | None = None,
    text_column: str | None = None,
    near_threshold: float = 0.8,
    near_method: str = "hybrid_lexical_v1",
    positive_label: str | None = None,
    average: str = "auto",
    prediction_task: str = "classification",
    tolerance: float = 0.005,
    metric_tolerances: Mapping[str, float] | None = None,
    extra_artifacts: list[tuple[str, Path]] | None = None,
    progress_callback: ProgressCallback | None = None,
) -> AuditReport:
    if (train_path is None) != (test_path is None):
        raise ValueError("train and test files must be supplied together")
    if not math.isfinite(tolerance) or tolerance < 0:
        raise ValueError("tolerance must be finite and non-negative")
    claim_tolerances: dict[str, float] = {}
    for metric, threshold in (metric_tolerances or {}).items():
        name = canonical_metric(metric)
        if not name or isinstance(threshold, bool) or not math.isfinite(threshold) or threshold < 0:
            raise ValueError(f"Invalid metric tolerance for {metric!r}")
        if name in claim_tolerances:
            raise ValueError(f"Duplicate metric tolerance for {name!r}")
        claim_tolerances[name] = threshold

    artifacts = [describe_artifact(report_path, "report")]
    for role, path in extra_artifacts or []:
        if role in {".", ".."} or not re.fullmatch(r"[A-Za-z0-9_.-]+", role):
            raise ValueError(f"invalid artifact role: {role}")
        artifacts.append(describe_artifact(path, role))
    _emit_progress(
        progress_callback,
        "claims",
        "started",
        {"message": f"Читаем утверждения из {report_path.name}"},
    )
    text = extract_document_text(report_path, selector=report_selector)
    claims = extract_claims(text)
    _emit_progress(
        progress_callback,
        "claims",
        "completed",
        {
            "message": f"Найдено числовых утверждений: {len(claims)}",
            "claim_count": len(claims),
        },
    )
    metric_evidence = {}
    metric_observations: list[tuple[str, MetricObservation]] = []
    evidence_conflicts: list[dict[str, object]] = []
    prediction_observations: dict[str, MetricObservation] = {}

    _emit_progress(
        progress_callback,
        "evidence",
        "started",
        {"message": "Пересчитываем метрики из предоставленных evidence"},
    )
    if metrics_path:
        artifacts.append(describe_artifact(metrics_path, "metrics"))
        _merge_metric_evidence(
            metric_evidence,
            load_metric_evidence(metrics_path, selector=metrics_selector),
            tolerance=tolerance,
            conflicts=evidence_conflicts,
            observations=metric_observations,
        )
    if detections_path:
        artifacts.append(describe_artifact(detections_path, "detections"))
        _merge_metric_evidence(
            metric_evidence,
            detection_evidence(detections_path),
            tolerance=tolerance,
            conflicts=evidence_conflicts,
            observations=metric_observations,
        )
    if predictions_path:
        declared_metrics = set(metric_evidence) | {claim.metric for claim in claims}
        artifacts.append(describe_artifact(predictions_path, "predictions"))
        prediction_observations = metric_evidence_from_predictions(
            predictions_path,
            positive_label=positive_label,
            average=average,
            task=prediction_task,
            declared_averages=frozenset(declared_metrics & AVERAGED_CLASSIFICATION_METRICS),
            include_balanced_accuracy=bool(
                declared_metrics & {"balanced_accuracy", "adjusted_balanced_accuracy"}
            ),
        )
        _merge_metric_evidence(
            metric_evidence,
            prediction_observations,
            tolerance=tolerance,
            conflicts=evidence_conflicts,
            observations=metric_observations,
        )
    observed = {name: evidence.value for name, evidence in metric_evidence.items()}
    _emit_progress(
        progress_callback,
        "evidence",
        "completed",
        {
            "message": f"Получено метрик: {len(metric_observations)}",
            "metric_count": len(metric_observations),
            "metrics": sorted(observed),
        },
    )

    _emit_progress(
        progress_callback,
        "matching",
        "started",
        {"message": "Сопоставляем claims, evidence и разделение данных"},
    )
    resolved_notebook_path = notebook_path
    if resolved_notebook_path is None and report_path.suffix.lower() == ".ipynb":
        resolved_notebook_path = report_path
    notebook = None
    if resolved_notebook_path:
        if resolved_notebook_path != report_path:
            artifacts.append(describe_artifact(resolved_notebook_path, "notebook"))
        notebook = audit_notebook(resolved_notebook_path)

    leakage = None
    prediction_alignment = None
    if train_path and test_path:
        artifacts.extend(
            [describe_artifact(train_path, "train"), describe_artifact(test_path, "test")]
        )
        leakage = audit_csv_splits(
            train_path,
            test_path,
            label_column=label_column,
            group_column=group_column,
            identity_columns=identity_columns,
            text_column=text_column,
            near_threshold=near_threshold,
            near_method=near_method,
        )
        if predictions_path:
            prediction_alignment = audit_prediction_alignment(
                test_path,
                predictions_path,
                label_column=label_column,
                identity_columns=identity_columns,
                task=prediction_task,
            )

    artifact_identities = [(item.role, item.filename) for item in artifacts]
    if len(set(artifact_identities)) != len(artifact_identities):
        raise ValueError("artifact roles and filenames must be unique")

    claim_evidence = metric_evidence
    if prediction_alignment and prediction_alignment["status"] == "mismatch":
        # Keep the submitted metrics in the certificate for inspection, but
        # never use misaligned predictions to verify a claim.
        excluded = {id(item) for item in prediction_observations.values()}
        claim_evidence = {}
        for metric, observation in metric_observations:
            if id(observation) in excluded:
                continue
            previous = claim_evidence.get(metric)
            if (
                previous is None
                or observation.evidence_level == "recomputed"
                or (previous.evidence_level == "reported")
            ):
                claim_evidence[metric] = observation
        metric_evidence = claim_evidence
        observed = {name: item.value for name, item in metric_evidence.items()}
    checks = check_claims(
        claims,
        {name: item.value for name, item in claim_evidence.items()},
        tolerance,
        evidence_levels={name: item.evidence_level for name, item in claim_evidence.items()},
        evidence_contexts={name: item.context for name, item in claim_evidence.items()},
        metric_tolerances=claim_tolerances,
    )
    findings: list[dict[str, object]] = []
    findings.extend(evidence_conflicts)
    if prediction_alignment and prediction_alignment["status"] != "verified":
        assert test_path is not None and predictions_path is not None
        mismatch = prediction_alignment["status"] == "mismatch"
        findings.append(
            {
                "severity": "high" if mismatch else "medium",
                "code": (
                    "prediction_alignment_mismatch"
                    if mismatch
                    else "prediction_alignment_inconclusive"
                ),
                "message": (
                    "Prediction rows conflict with the supplied test data."
                    if mismatch
                    else "Prediction linkage to the supplied test data could not be established."
                ),
                "issues": prediction_alignment["issues"],
                "sources": [test_path.name, predictions_path.name],
            }
        )
    if (
        predictions_path
        and prediction_task == "classification"
        and average == "auto"
        and positive_label is None
        and any(claim.metric == "f1" for claim in claims)
    ):
        findings.append(
            {
                "severity": "medium",
                "code": "implicit_f1_average",
                "message": "Unqualified F1 uses macro averaging here. Confirm the averaging rule or specify the positive class before accepting this comparison.",
            }
        )
    if not claims and metric_evidence:
        findings.append(
            {
                "severity": "medium",
                "code": "no_metric_claims_detected",
                "message": "Metric evidence was supplied, but no supported metric claim was found.",
            }
        )
    elif not claims and not any((resolved_notebook_path, train_path, test_path)):
        findings.append(
            {
                "severity": "medium",
                "code": "nothing_auditable_detected",
                "message": "No metric claims, split pair, or notebook were supplied for audit.",
            }
        )
    if notebook:
        findings.extend(notebook.findings)
    for check in checks:
        if check.status == "mismatch":
            findings.append(
                {
                    "severity": "high",
                    "code": "claim_metric_mismatch",
                    "message": (
                        f"Claimed {check.claim.metric}={check.claim.value:.4f}, "
                        f"observed {check.observed:.4f}."
                    ),
                    "line": check.claim.line,
                }
            )
        elif check.status == "no_evidence":
            findings.append(
                {
                    "severity": "medium",
                    "code": "claim_without_evidence",
                    "message": f"No metric evidence for {check.claim.metric} claim.",
                    "line": check.claim.line,
                }
            )

    if leakage:
        if leakage.exact_overlap_test_rows:
            findings.append(
                {
                    "severity": "high",
                    "code": "exact_split_overlap",
                    "message": (
                        f"{leakage.exact_overlap_test_rows}/{leakage.test_rows} test rows "
                        "also occur in train."
                    ),
                }
            )
        if leakage.normalized_only_overlap_test_rows:
            findings.append(
                {
                    "severity": "high",
                    "code": "normalized_split_overlap",
                    "message": (
                        f"{leakage.normalized_only_overlap_test_rows}/{leakage.test_rows} "
                        "additional test rows occur in train only after normalization."
                    ),
                }
            )
        if leakage.overlapping_group_count:
            findings.append(
                {
                    "severity": "high",
                    "code": "group_split_overlap",
                    "message": (
                        f"{leakage.overlapping_group_count} values of {group_column} occur in both splits."
                    ),
                }
            )
        if leakage.near_overlap_test_rows:
            findings.append(
                {
                    "severity": "medium",
                    "code": "near_text_split_overlap",
                    "message": (
                        f"{leakage.near_overlap_test_rows}/{leakage.test_rows} test rows have "
                        f"text similarity >= {near_threshold:.2f} with train."
                    ),
                }
            )

    parameters = {
        "tolerance": tolerance,
        "report_selector": report_selector,
        "metrics_selector": metrics_selector,
        "label_column": label_column,
        "group_column": group_column,
        "identity_columns": identity_columns,
        "text_column": text_column,
        "near_threshold": near_threshold,
        "near_method": near_method,
        "positive_label": positive_label,
        "average": average,
        "prediction_task": prediction_task,
        "extra_artifacts": [
            {"role": role, "filename": path.name} for role, path in extra_artifacts or []
        ],
    }
    if claim_tolerances:
        parameters["metric_tolerances"] = claim_tolerances
    if prediction_alignment is not None:
        parameters["prediction_alignment"] = prediction_alignment
    status = "needs_review" if findings else "passed"
    _emit_progress(
        progress_callback,
        "matching",
        "completed",
        {
            "message": f"Сопоставлено выводов: {len(checks)}; замечаний: {len(findings)}",
            "check_count": len(checks),
            "finding_count": len(findings),
            "status": status,
        },
    )
    _emit_progress(
        progress_callback,
        "certificate",
        "started",
        {"message": "Строим evidence graph и криптографический сертификат"},
    )
    evidence_graph = build_evidence_graph(
        tool_version=__version__,
        status=status,
        artifacts=artifacts,
        claims=checks,
        metric_evidence=metric_evidence,
        metric_observations=metric_observations,
        findings=findings,
        parameters=parameters,
    )
    result = AuditReport(
        schema_version="1.2",
        tool_version=__version__,
        created_at=datetime.now(UTC).isoformat(),
        status=status,
        artifacts=artifacts,
        claims=checks,
        observed_metrics=observed,
        metric_evidence=metric_evidence,
        leakage=leakage,
        notebook=notebook,
        findings=findings,
        parameters=parameters,
        evidence_graph=evidence_graph,
    )
    sealed = seal_report(result)
    _emit_progress(
        progress_callback,
        "certificate",
        "completed",
        {
            "message": f"Сертификат готов: {sealed.certificate_sha256[:12]}...",
            "certificate_sha256": sealed.certificate_sha256,
            "graph_sha256": sealed.evidence_graph.graph_sha256 if sealed.evidence_graph else None,
        },
    )
    return sealed


def _emit_progress(
    callback: ProgressCallback | None,
    stage: str,
    state: str,
    detail: dict[str, object],
) -> None:
    if callback is not None:
        callback(stage, state, detail)


def _merge_metric_evidence(
    existing: dict[str, MetricObservation],
    incoming: dict[str, MetricObservation],
    *,
    tolerance: float,
    conflicts: list[dict[str, object]],
    observations: list[tuple[str, MetricObservation]],
) -> None:
    priority = {"reported": 0, "recomputed": 1}
    for metric, observation in incoming.items():
        observations.append((metric, observation))
        previous = existing.get(metric)
        if previous is not None and abs(previous.value - observation.value) > tolerance:
            conflicts.append(
                {
                    "severity": "high",
                    "code": "metric_evidence_conflict",
                    "message": (
                        f"Conflicting {metric} evidence: {previous.value:.8g} from "
                        f"{previous.source} versus {observation.value:.8g} from "
                        f"{observation.source}."
                    ),
                    "metric": metric,
                    "sources": [previous.source, observation.source],
                    "values": [previous.value, observation.value],
                }
            )
        if (
            previous is None
            or priority[observation.evidence_level] >= priority[previous.evidence_level]
        ):
            existing[metric] = observation
