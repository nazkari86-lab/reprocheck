"""Replay known third-party corrections against their aligned evidence artifacts."""

import argparse
import hashlib
import json
import re
from collections import Counter
from dataclasses import dataclass, replace
from pathlib import Path

import reprocheck
from benchmarks.upstream_discovery_v4 import verify_raw_evidence
from reprocheck.claims import check_claims, extract_claims, extract_table_claims
from reprocheck.models import Claim


ROOT = Path(__file__).resolve().parents[2]
LEGACY = ROOT / "benchmarks/upstream_corrections"
RAW = ROOT / "benchmarks/upstream_discovery_v4"

LOG_METRICS = {
    "bbox_mAP": ("box_ap", 0.0005),
    "coco/bbox_mAP": ("box_ap", 0.0005),
    "mIoU": ("miou", 0.00005),
    "Overall/L1 mAP": ("map_l1", 0.0005),
}


@dataclass(frozen=True)
class Pair:
    case: str
    url: str
    metric: str
    before_file: Path
    after_file: Path
    before_text: str
    after_text: str
    before_number: float
    after_number: float
    reference: float
    tolerance: float
    evidence_type: str
    evidence_files: tuple[Path, ...]


def read_json(path: Path) -> dict:
    return json.loads(path.read_text(encoding="utf-8"))


def digest(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def checked_file(root: Path, name: str, lock: dict) -> Path:
    path = root / name
    if digest(path) != lock[name]["sha256"]:
        raise ValueError(f"Digest differs from source lock: {path}")
    return path


def legacy_pairs(selected: list[str]) -> list[Pair]:
    corrections = read_json(LEGACY / "manifest.json")["corrections"]
    lock = read_json(LEGACY / "sources.lock.json")["files"]
    result = []
    for case in corrections:
        if case["id"] not in selected:
            continue
        evidence = case["raw_evidence"]
        suffix = Path(case["path"]).suffix
        before, after = (
            checked_file(LEGACY / "sources", case["id"] + f".{side}" + suffix, lock)
            for side in ("before", "after")
        )
        source = checked_file(
            LEGACY / "sources", case["id"] + ".evidence" + evidence.get("suffix", ".jsonl"), lock
        )
        if evidence.get("format") == "claim":
            excerpts = re.findall(r"Processing time:\s*([0-9]+) seconds", source.read_text())
            if len(excerpts) != 1:
                raise ValueError(f"Expected one external processing time in {source}")
            metric, tolerance, reference = "runtime_seconds", 0.5, float(excerpts[0])
            evidence_type = "separate_benchmark_report"
        else:
            key = evidence["json_key"]
            metric, tolerance = LOG_METRICS[key]
            values = []
            for line in source.read_text().splitlines():
                row = json.loads(line)
                if key in row:
                    values.append(float(row[key]))
            if not values:
                raise ValueError(f"No values for {key} in {source}")
            reference = values[-1]
            evidence_type = "published_evaluation_log"
        changes = [c for c in case["changes"] if c["after_claim"]["metric"] == metric]
        if len(changes) != 1 or changes[0]["count"] != 1:
            raise ValueError(f"Ambiguous evidence alignment for {case['id']} / {metric}")
        change = changes[0]
        result.append(
            Pair(
                case["id"],
                case["pull_request"],
                metric,
                before,
                after,
                change["before"],
                change["after"],
                change["before_claim"]["value"],
                change["after_claim"]["value"],
                reference,
                tolerance,
                evidence_type,
                (source,),
            )
        )
    if {p.case for p in result} != set(selected):
        raise ValueError("The selected cases differ from the aligned cases")
    return result


def row_references() -> dict[str, dict[str, float]]:
    verify_raw_evidence.verify_integrity()
    popoto = verify_raw_evidence.verify_popoto()["recomputed"]
    lore = verify_raw_evidence.verify_lore()
    lore_values = {**lore["recomputed"], **lore["deltas"]}
    for metric in ("mean_tokens", "mean_tool_calls", "mean_wall_time_seconds"):
        lore_values[metric + "_delta_percent"] = (
            100 * lore_values[metric + "_delta"] / lore_values[metric + "_control"]
        )
    sestrav = verify_raw_evidence.verify_sestrav()
    if len(sestrav["feature_modes"]) != 1:
        raise ValueError("The feature count is ambiguous")
    return {
        "popoto-locomo-gold-blind-scoring": {
            metric.replace("recall_at_", "recall_"): value for metric, value in popoto.items()
        },
        "lore-esbuild-ground-truth-correction": lore_values,
        "sestrav-feature-count-label-correction": {
            "feature_count": float(sestrav["feature_modes"][0])
        },
    }


def row_tolerance(case: str, metric: str) -> float:
    if case.startswith("popoto-"):
        return 0.00005
    if metric == "feature_count":
        return 0.0
    if metric.startswith("mean_tokens") and not metric.endswith("_percent"):
        return 0.5
    if metric.startswith("mean_") or metric.endswith("_pp"):
        return 0.05
    return 0.0005


def row_pairs(selected: list[str]) -> list[Pair]:
    references = row_references()
    lock = read_json(RAW / "sources.lock.json")["files"]
    cases = read_json(RAW / "cases.json")["cases"]
    result = []
    for case in cases:
        name = case["id"]
        if name not in selected:
            continue
        files = tuple(sorted((RAW / "raw_evidence").glob(name + "--*")))
        expected_metrics = references[name]
        for claim in case["claims"]:
            metric = claim["metric"]
            if metric not in expected_metrics:
                raise ValueError(f"No aligned reference for {name}/{metric}")
            stem = name + "--" + claim["file"].replace("/", "__")
            before, after = (
                checked_file(RAW / "sources", f"{stem}.{side}.md", lock)
                for side in ("before", "after")
            )
            result.append(
                Pair(
                    name,
                    f"https://github.com/{case['repository']}/pull/{case['pull_request']}",
                    metric,
                    before,
                    after,
                    claim["before_snippet"],
                    claim["after_snippet"],
                    claim["before_value"],
                    claim["after_value"],
                    expected_metrics[metric],
                    row_tolerance(name, metric),
                    "row_derived_reference",
                    files,
                )
            )
    if {p.case for p in result} != set(selected):
        raise ValueError("The selected row-backed cases differ from the aligned cases")
    return result


def with_scope(claim: Claim, metric: str) -> Claim | None:
    if claim.metric == metric:
        return claim
    # The table reader represents a column's name as context, while the frozen
    # labels express the same column as a metric suffix.
    system = claim.context.get("system", "").casefold()
    if system == "lore-enabled":
        system = "lore"
    if system in {"control", "lore", "delta"} and metric == f"{claim.metric}_{system}":
        return replace(claim, metric=metric)
    if system == "delta":
        if metric == f"{claim.metric}_delta_pp":
            return replace(claim, metric=metric, value=claim.value * 100)
    return None


def read_claims(path: Path) -> list[Claim]:
    text = path.read_text(encoding="utf-8")
    claims = extract_claims(text)
    if path.name.startswith("lore-esbuild-"):
        # The general parser filters delta and goal columns; here the protocol
        # evaluates a known results table with two observed arms.
        claims.extend(c for c in extract_table_claims(text) if c not in claims)
    return claims


def score(pair: Pair, claims: dict, default_tolerance: float) -> dict:
    evidence = {pair.metric: pair.reference}
    computed = pair.evidence_type == "row_derived_reference"
    outcomes = {}
    for version, path, snippet, expected in (
        ("before", pair.before_file, pair.before_text, pair.before_number),
        ("after", pair.after_file, pair.after_text, pair.after_number),
    ):
        candidates = [
            mapped
            for c in claims[path]
            if snippet.strip() in c.raw_text and (mapped := with_scope(c, pair.metric)) is not None
        ]
        if len(candidates) != 1 or abs(candidates[0].value - expected) > 1e-12:
            outcomes[version] = {
                "source_line": None,
                "source_sha256": digest(path),
                "value": None,
                "default": "unresolved",
                "precision_matched": "unresolved",
                "report_only": "unresolved",
                "matching_candidates": len(candidates),
            }
            continue
        levels = {pair.metric: "recomputed" if computed else "reported"}
        outcomes[version] = {
            "source_line": candidates[0].line,
            "source_sha256": digest(path),
            "value": candidates[0].value,
            "default": check_claims(candidates, evidence, default_tolerance, levels)[0].status,
            "precision_matched": check_claims(candidates, evidence, pair.tolerance, levels)[
                0
            ].status,
            "report_only": check_claims(candidates, {}, pair.tolerance)[0].status,
        }
    return {
        "case": pair.case,
        "source": pair.url,
        "metric": pair.metric,
        "reference": pair.reference,
        "tolerance": pair.tolerance,
        "evidence_type": pair.evidence_type,
        "evidence_files": {
            str(path.relative_to(ROOT)): digest(path) for path in pair.evidence_files
        },
        **outcomes,
    }


def summarize(rows: list[dict]) -> dict:
    return {
        "corrections": len({row["case"] for row in rows}),
        "metric_pairs": len(rows),
        "evidence_types": dict(Counter(row["evidence_type"] for row in rows)),
        "conditions": {
            policy: {
                side: dict(Counter(row[side][policy] for row in rows))
                for side in ("before", "after")
            }
            for policy in ("report_only", "default", "precision_matched")
        },
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--wheel", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    protocol_path = Path(__file__).with_name("protocol.json")
    protocol = read_json(protocol_path)
    wheel = args.wheel.resolve()
    if (
        digest(wheel) != protocol["evaluator"]["wheel_sha256"]
        or not Path(reprocheck.__file__).resolve().is_relative_to(wheel)
        or reprocheck.__version__ != protocol["evaluator"]["version"]
    ):
        raise ValueError("Set PYTHONPATH to the pinned evaluator wheel")
    for local, expected_digest in protocol["inputs"].items():
        if digest(ROOT / local) != expected_digest:
            raise ValueError(f"Research input failed its SHA-256 check: {local}")
    selection = protocol["selection"]
    pairs = legacy_pairs(selection["legacy_upstream"]) + row_pairs(
        selection["developer_corpus_raw_rows"]
    )
    claims = {
        path: read_claims(path)
        for path in sorted({path for pair in pairs for path in (pair.before_file, pair.after_file)})
    }
    rows = [score(pair, claims, protocol["tolerances"]["default_comparator"]) for pair in pairs]
    summary = summarize(rows)
    result = {
        "schema_version": "reprocheck.natural-correction-audit.result.v1",
        "protocol_sha256": digest(protocol_path),
        "evaluator": protocol["evaluator"],
        "summary": summary,
        "scope": protocol["scope"],
        "rows": rows,
    }
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(result, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    print(json.dumps(summary, sort_keys=True))


if __name__ == "__main__":
    main()
