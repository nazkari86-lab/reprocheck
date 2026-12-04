"""Reproduce a locked audit against independently published prediction files."""

import argparse
import csv
import hashlib
import json
from concurrent.futures import ThreadPoolExecutor
from decimal import Decimal, InvalidOperation, localcontext
from pathlib import Path
from tempfile import TemporaryDirectory
from urllib.request import urlopen

from reprocheck import __version__, run_audit


ROOT = Path(__file__).resolve().parent


def checked_source(base: str, source_dir: Path, entry: dict) -> bytes:
    path = source_dir / entry["path"]
    if path.is_file():
        data = path.read_bytes()
    else:
        with urlopen(base + entry["path"], timeout=20) as response:
            data = response.read(entry["size"] + 1)
    git_blob = f"blob {len(data)}\0".encode() + data
    if len(data) != entry["size"] or hashlib.sha1(git_blob).hexdigest() != entry["git_blob_sha1"]:
        raise ValueError(f"Source Git hash or length differs for {entry['path']}")
    if not path.is_file():
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(data)
    return data


def read_results(data: bytes, task: str, dataset: str) -> tuple[Decimal, Decimal, list[list[str]]]:
    lines = data.decode().splitlines()
    if len(lines) < 4:
        raise ValueError("missing evaluation rows")
    header = next(csv.reader([lines[0]]))
    if (
        len(header) < 4
        or header[0] != dataset
        or header[2].casefold() != "test"
        or header[3] != "0"
    ):
        raise ValueError("unexpected dataset, split or resample")
    declared = Decimal(next(csv.reader([lines[2]]))[0])
    if not declared.is_finite() or declared < 0 or task == "classification" and declared > 1:
        raise ValueError("non-finite or out-of-range reported value")
    rows = [row[:2] for row in csv.reader(lines[3:])]
    if any(len(row) != 2 or not all(row) for row in rows):
        raise ValueError("missing case label or prediction")
    pairs = [(Decimal(actual), Decimal(predicted)) for actual, predicted in rows]
    if any(not actual.is_finite() or not predicted.is_finite() for actual, predicted in pairs):
        raise ValueError("non-finite label or prediction")
    with localcontext() as context:
        context.prec = 50
        if task == "classification":
            recalculated = Decimal(sum(a == p for a, p in pairs)) / len(pairs)
            return declared, recalculated, rows
        mse = sum((a - p) ** 2 for a, p in pairs) / len(pairs)
        return declared.sqrt(), mse.sqrt(), rows


def check_case(entry: dict, data: bytes, policy: dict, working: Path) -> dict:
    parts = Path(entry["path"]).parts
    task, model, dataset = parts[-5], parts[-4], parts[-2]
    detail = {
        "source": entry["path"],
        "sha256": hashlib.sha256(data).hexdigest(),
        "task": task,
        "model": model,
        "dataset": dataset,
    }
    try:
        declared, reference, pairs = read_results(data, task, dataset)
    except (ValueError, InvalidOperation, IndexError) as error:
        return {**detail, "unresolved": str(error)}
    tolerance = Decimal(policy["absolute_tolerance_scale"][task])
    if task == "regression":
        tolerance *= max(Decimal(1), abs(declared))
    mutation = policy["mutation"]
    if task == "classification":
        delta = Decimal(mutation["classification_delta"])
        changed = declared - delta if declared + delta > 1 else declared + delta
        name, metric = "Accuracy", "accuracy"
    else:
        changed = declared * (1 + Decimal(mutation["regression_relative_increase"]))
        changed += Decimal(mutation["regression_additive_increase"])
        name, metric = "RMSE", "rmse"
    predictions = working / "predictions.csv"
    with predictions.open("w", newline="", encoding="utf-8") as handle:
        csv.writer(handle).writerows([["y_true", "y_pred"], *pairs])
    arms = {}
    for variant, value in [("intact", declared), ("mutated", changed)]:
        report = working / "report.md"
        report.write_text(f"{name}: {float(value):.17g}\n", encoding="utf-8")
        reference_status = "verified" if abs(value - reference) <= tolerance else "mismatch"
        outcome = {"reference_status": reference_status, "reported_value": str(value)}
        for arm, path in [("report_only", None), ("raw_predictions", predictions)]:
            audit = run_audit(
                report_path=report,
                predictions_path=path,
                prediction_task=task,
                tolerance=float(tolerance),
            )
            checks = [check for check in audit.claims if check.claim.metric == metric]
            if len(checks) != 1 or len(audit.claims) != 1:
                raise ValueError(f"Expected one {metric} claim, observed {len(audit.claims)}")
            check = checks[0]
            outcome[arm] = {"status": check.status, "observed": check.observed}
        arms[variant] = outcome
    return {
        **detail,
        "predictions": len(pairs),
        "metric": metric,
        "reference_value": str(reference),
        "absolute_tolerance": str(tolerance),
        "arms": arms,
    }


def summarize(cases: list[dict]) -> dict:
    summary = {"selected": len(cases), "assessed": 0, "predictions": 0, "unresolved_files": 0}
    for variant in ("intact", "mutated"):
        summary[variant] = dict.fromkeys(
            (
                "reference_discrepancies",
                "reference_matches",
                "raw_mismatches",
                "raw_verified",
                "raw_agrees_with_reference",
                "report_only_no_evidence",
            ),
            0,
        )
    for case in cases:
        if "unresolved" in case:
            summary["unresolved_files"] += 1
            continue
        summary["assessed"] += 1
        summary["predictions"] += case["predictions"]
        for variant, outcome in case["arms"].items():
            counts = summary[variant]
            mismatch = outcome["reference_status"] == "mismatch"
            counts["reference_discrepancies" if mismatch else "reference_matches"] += 1
            verdict = outcome["raw_predictions"]["status"]
            counts["raw_mismatches"] += verdict == "mismatch"
            counts["raw_verified"] += verdict == "verified"
            counts["raw_agrees_with_reference"] += verdict == outcome["reference_status"]
            counts["report_only_no_evidence"] += outcome["report_only"]["status"] == "no_evidence"
    return summary


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--wheel", type=Path, required=True)
    parser.add_argument("--sources", type=Path, default=ROOT / "sources")
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    locked = (ROOT / "protocol.json").read_bytes()
    policy = json.loads(locked)
    wheel = args.wheel.resolve()
    if hashlib.sha256(wheel.read_bytes()).hexdigest() != policy["evaluator"]["wheel_sha256"]:
        raise ValueError("Evaluator wheel SHA-256 differs from the locked protocol")
    if __version__ != policy["evaluator"]["version"]:
        raise ValueError("Evaluator version differs from the locked protocol")
    import reprocheck

    if not Path(reprocheck.__file__).resolve().is_relative_to(wheel):
        raise ValueError("Set PYTHONPATH to the locked wheel before launching this runner")
    base = f"https://raw.githubusercontent.com/{policy['repository']}/{policy['commit']}/"
    with ThreadPoolExecutor(max_workers=5) as pool:
        payloads = list(
            pool.map(lambda entry: checked_source(base, args.sources, entry), policy["inputs"])
        )
    with TemporaryDirectory(prefix="reprocheck-tsml-") as temp:
        cases = [
            check_case(entry, data, policy, Path(temp))
            for entry, data in zip(policy["inputs"], payloads)
        ]
    totals = summarize(cases)
    by_task = {
        task: summarize([c for c in cases if c["task"] == task])
        for task in ("classification", "regression")
    }
    result = {
        "protocol_sha256": hashlib.sha256(locked).hexdigest(),
        "source_commit": policy["commit"],
        "evaluator": policy["evaluator"],
        "summary": totals,
        "by_task": by_task,
        "cases": cases,
    }
    args.output.parent.mkdir(exist_ok=True, parents=True)
    args.output.write_text(json.dumps(result, sort_keys=True, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(totals, sort_keys=True))


if __name__ == "__main__":
    main()
