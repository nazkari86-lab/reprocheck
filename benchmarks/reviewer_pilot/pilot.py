"""Offline reviewer pilot coordinator. Keep this file and private keys away from reviewers."""

from __future__ import annotations

import argparse
import csv
import hashlib
import io
import json
import math
import re
import sys
import zipfile
from pathlib import Path
from statistics import mean, median
from typing import Any

HERE = Path(__file__).resolve().parent
SCHEMA = "reprocheck.reviewer-pilot.v1"
# Designed controls. Each pair differs in precisely one decision-relevant property.
# These definitions and the coordinator key must never be distributed to reviewers.
PAIRS = (
    (("image", "audio"), "metric", 8),
    (("sensor", "text"), "metric", 7),
    (("session", "device"), "split", 8),
    (("sample", "record"), "split", 9),
)


def dump(path: Path, obj: Any) -> None:
    path.write_text(
        json.dumps(obj, ensure_ascii=False, indent=2, sort_keys=True) + "\n", encoding="utf-8"
    )


def read(path: Path) -> Any:
    return json.loads(path.read_text(encoding="utf-8"))


def digest(obj: Any) -> str:
    return hashlib.sha256(
        json.dumps(obj, sort_keys=True, separators=(",", ":")).encode()
    ).hexdigest()


def csv_text(header: list[str], rows: list[list[Any]]) -> str:
    stream = io.StringIO(newline="")
    writer = csv.writer(stream, lineterminator="\n")
    writer.writerow(header)
    writer.writerows(rows)
    return stream.getvalue()


def case_id(pair: int, variant: int) -> str:
    return hashlib.sha256(f"reviewer-pilot-v1/{pair}/{variant}".encode()).hexdigest()[:10]


def case_files(pair: int, variant: int) -> dict[str, str]:
    names, family, base_correct = PAIRS[pair]
    name = names[variant]
    correct = base_correct
    # variant 1 is the designed defect; accuracy errors and split overlap are independent.
    hits = correct - int(variant == 1 and family == "metric")
    predictions = [
        [str(i % 2), str(i % 2 if (i + 3 * pair + variant) % 10 < hits else 1 - i % 2)]
        for i in range(10)
    ]
    train = [[f"{name}-{i:02}", str(i % 2)] for i in range(1, 5)]
    test = [[f"{name}-{i:02}", str(i % 2)] for i in range(6, 16)]
    if variant == 1 and family == "split":
        test[0] = train[1][:]
    value = correct / 10
    manifest = {
        "schema_version": "reprocheck.project.v1",
        "experiments": [
            {
                "id": "review",
                "report": "report.md",
                "metrics": "metrics.json",
                "predictions": "predictions.csv",
                "train": "train.csv",
                "test": "test.csv",
                "label_column": "label",
                "identity_columns": ["id"],
            }
        ],
    }
    return {
        "report.md": f"# {name.title()} classifier evaluation\n\nAccuracy: {value:.0%}\n\nThe training and test sets contain distinct IDs.\n",
        "metrics.json": json.dumps({"accuracy": value}) + "\n",
        "predictions.csv": csv_text(
            ["id", "y_true", "y_pred"], [[r[0], *v] for r, v in zip(test, predictions, strict=True)]
        ),
        "train.csv": csv_text(["id", "label"], train),
        "test.csv": csv_text(["id", "label"], test),
        "reprocheck.json": json.dumps(manifest, indent=2) + "\n",
    }


def schedule(slot: int) -> list[dict[str, str]]:
    if slot < 0:
        raise ValueError("slot must be nonnegative")
    rows = []
    for pair in range(4):
        for variant in range(2):
            assisted = (variant ^ (pair % 2) ^ (slot % 2)) == 1
            rows.append(
                {"id": case_id(pair, variant), "condition": "assisted" if assisted else "manual"}
            )
    # Interleave matched cases, then rotate positions across allocation blocks.
    rows = [rows[i] for i in (0, 2, 4, 6, 1, 3, 5, 7)]
    shift = (slot // 2) % len(rows)
    rows = rows[shift:] + rows[:shift]
    return rows


def gold() -> dict[str, str]:
    return {case_id(p, v): "defect" if v else "clean" for p in range(4) for v in range(2)}


def prepare(root: Path) -> None:
    root.mkdir(parents=True, exist_ok=False)
    private = root / "coordinator"
    private.mkdir(mode=0o700)
    payload = {"schema": SCHEMA, "cases": gold(), "issued": {}}
    payload["sha256"] = digest(payload)
    dump(private / "key.json", payload)
    (private / "key.json").chmod(0o600)


def key_read(path: Path) -> dict[str, Any]:
    key = read(path)
    if not isinstance(key, dict) or key.get("schema") != SCHEMA or key.get("cases") != gold():
        raise ValueError("invalid coordinator key")
    if key.get("sha256") != digest({k: v for k, v in key.items() if k != "sha256"}):
        raise ValueError("coordinator key checksum mismatch")
    return key


def archive(path: Path, files: dict[str, str]) -> None:
    with zipfile.ZipFile(path, "x", compression=zipfile.ZIP_DEFLATED) as out:
        for name, content in sorted(files.items()):
            info = zipfile.ZipInfo(name, date_time=(2026, 1, 1, 0, 0, 0))
            info.compress_type = zipfile.ZIP_DEFLATED
            out.writestr(info, content.encode("utf-8"))


def make_packet(code: str, slot: int, preview: bool) -> dict[str, Any]:
    assignments = schedule(slot)
    artifact_hashes = {}
    for pair in range(4):
        for variant in range(2):
            artifact_hashes[case_id(pair, variant)] = {
                name: hashlib.sha256(content.encode()).hexdigest()
                for name, content in case_files(pair, variant).items()
            }
    packet = {
        "schema": SCHEMA,
        "code": code,
        "preview": preview,
        "assignments": assignments,
        "artifact_sha256": artifact_hashes,
        "page_template_sha256": hashlib.sha256((HERE / "reviewer.html").read_bytes()).hexdigest(),
    }
    packet["sha256"] = digest(packet)
    return packet


def issue(
    key_path: Path, output: Path, code: str, slot: int, approval: str, *, preview: bool = False
) -> None:
    key = key_read(key_path)
    if not re.fullmatch(r"[A-Za-z0-9_-]{1,40}", code):
        raise ValueError("code must contain 1–40 letters, digits, underscores or hyphens")
    if not preview and len(approval.strip()) < 4:
        raise ValueError("record a real approval reference before issuing")
    schedule(slot)
    if not preview and (
        code in key["issued"] or any(x["slot"] == slot for x in key["issued"].values())
    ):
        raise ValueError("participant code or allocation slot already issued")
    output.mkdir(parents=True, exist_ok=False)
    for p in range(4):
        for v in range(2):
            cid = case_id(p, v)
            files = case_files(p, v)
            folder = output / "cases" / cid
            folder.mkdir(parents=True)
            for name, text in files.items():
                (folder / name).write_text(text, encoding="utf-8")
            archive(output / "cases" / f"{cid}.zip", files)
    packet = make_packet(code, slot, preview)
    encoded = json.dumps(packet, ensure_ascii=True).replace("<", "\\u003c")
    template = (HERE / "reviewer.html").read_text(encoding="utf-8")
    (output / "reviewer.html").write_text(template.replace("__PACKET__", encoded), encoding="utf-8")
    if not preview:
        key["issued"][code] = {
            "slot": slot,
            "packet_sha256": packet["sha256"],
            "approval": approval.strip(),
        }
        key["sha256"] = digest({k: v for k, v in key.items() if k != "sha256"})
        dump(key_path, key)
        key_path.chmod(0o600)


def score(key_path: Path, paths: list[Path]) -> dict[str, Any]:
    key = key_read(key_path)
    seen: set[str] = set()
    participants = []
    hashes = []
    for path in paths:
        response = read(path)
        if (
            not isinstance(response, dict)
            or response.get("schema") != SCHEMA
            or response.get("preview") is not False
        ):
            raise ValueError("invalid response or preview response")
        code = response.get("code")
        if not isinstance(code, str) or code not in key["issued"] or code in seen:
            raise ValueError("unknown or duplicate participant code")
        seen.add(code)
        issue_record = key["issued"][code]
        if (
            response.get("packet_sha256") != issue_record["packet_sha256"]
            or make_packet(code, issue_record["slot"], False)["sha256"]
            != issue_record["packet_sha256"]
        ):
            raise ValueError("packet checksum mismatch")
        if response.get("consent") is not True or response.get("independent") is not True:
            raise ValueError("consent and independent review confirmation required")
        assignments = schedule(issue_record["slot"])
        answers = response.get("responses")
        if not isinstance(answers, list) or len(answers) != len(assignments):
            raise ValueError("incomplete response")
        buckets: dict[str, list[dict[str, Any]]] = {"manual": [], "assisted": []}
        for expected, answer in zip(assignments, answers, strict=True):
            if not isinstance(answer, dict) or answer.get("id") != expected["id"]:
                raise ValueError("case order or identity mismatch")
            verdict = answer.get("verdict")
            seconds = answer.get("seconds")
            confidence = answer.get("confidence")
            if verdict not in ("clean", "defect", "abstain"):
                raise ValueError("invalid verdict")
            if (
                isinstance(seconds, bool)
                or not isinstance(seconds, (int, float))
                or not math.isfinite(seconds)
                or seconds <= 0
            ):
                raise ValueError("duration must be positive and finite")
            if type(confidence) is not int or not 1 <= confidence <= 5:
                raise ValueError("confidence must be an integer from 1 to 5")
            truth = key["cases"][expected["id"]]
            buckets[expected["condition"]].append(
                {"truth": truth, "verdict": verdict, "seconds": seconds}
            )
        summaries = {}
        for condition, entries in buckets.items():
            summaries[condition] = {
                "accuracy": sum(x["truth"] == x["verdict"] for x in entries) / len(entries),
                "seconds": sum(x["seconds"] for x in entries),
                "false_alarms": sum(
                    x["truth"] == "clean" and x["verdict"] == "defect" for x in entries
                ),
                "clean_cases": sum(x["truth"] == "clean" for x in entries),
                "misses": sum(x["truth"] == "defect" and x["verdict"] == "clean" for x in entries),
                "abstentions": sum(x["verdict"] == "abstain" for x in entries),
            }
        participants.append(summaries)
        hashes.append(hashlib.sha256(path.read_bytes()).hexdigest())
    n = len(participants)
    result: dict[str, Any] = {
        "schema": SCHEMA,
        "participants_completed": n,
        "status": "no_human_data" if not n else "descriptive_pilot",
        "minimum_for_planned_review": 12,
        "response_sha256": sorted(hashes),
        "conditions": {},
    }
    if n:
        for condition in ("manual", "assisted"):
            rows = [p[condition] for p in participants]
            result["conditions"][condition] = {
                "mean_accuracy": mean(r["accuracy"] for r in rows),
                "median_total_seconds": median(r["seconds"] for r in rows),
                "false_alarms": sum(r["false_alarms"] for r in rows),
                "clean_cases": sum(r["clean_cases"] for r in rows),
                "misses": sum(r["misses"] for r in rows),
                "abstentions": sum(r["abstentions"] for r in rows),
            }
        result["paired_mean_accuracy_difference"] = mean(
            p["assisted"]["accuracy"] - p["manual"]["accuracy"] for p in participants
        )
        result["paired_median_seconds_difference"] = median(
            p["assisted"]["seconds"] - p["manual"]["seconds"] for p in participants
        )
    return result


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)
    p = sub.add_parser("prepare")
    p.add_argument("output", type=Path)
    p = sub.add_parser("issue")
    p.add_argument("--key", type=Path, required=True)
    p.add_argument("--output", type=Path, required=True)
    p.add_argument("--code", required=True)
    p.add_argument("--slot", type=int, required=True)
    p.add_argument("--approval", required=True)
    p = sub.add_parser("preview")
    p.add_argument("--key", type=Path, required=True)
    p.add_argument("--output", type=Path, required=True)
    p = sub.add_parser("score")
    p.add_argument("--key", type=Path, required=True)
    p.add_argument("--output", type=Path, required=True)
    p.add_argument("responses", type=Path, nargs="*")
    args = parser.parse_args()
    try:
        if args.command == "prepare":
            prepare(args.output)
        elif args.command == "issue":
            issue(args.key, args.output, args.code, args.slot, args.approval)
        elif args.command == "preview":
            issue(args.key, args.output, "PREVIEW", 0, "", preview=True)
        else:
            result = score(args.key, args.responses)
            with args.output.open("x", encoding="utf-8") as out:
                json.dump(result, out, indent=2, sort_keys=True)
                out.write("\n")
    except (ValueError, OSError, KeyError, TypeError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        raise SystemExit(1) from exc


if __name__ == "__main__":
    main()
