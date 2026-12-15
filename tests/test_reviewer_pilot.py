"""Designed fixtures only. No test response represents a human participant."""

import hashlib
import importlib.util
import json
import zipfile
from collections import Counter
from pathlib import Path

import pytest

from reprocheck.batch import load_project_manifest
from reprocheck.audit import run_audit

spec = importlib.util.spec_from_file_location(
    "pilot", Path(__file__).resolve().parents[1] / "benchmarks" / "reviewer_pilot" / "pilot.py"
)
assert spec and spec.loader
pilot = importlib.util.module_from_spec(spec)
spec.loader.exec_module(pilot)


def test_balanced_unique_schedule() -> None:
    counts: Counter[tuple[str, str]] = Counter()
    positions: Counter[tuple[str, int]] = Counter()
    for slot in range(16):
        rows = pilot.schedule(slot)
        assert len({r["id"] for r in rows}) == 8
        assert Counter(r["condition"] for r in rows) == {"manual": 4, "assisted": 4}
        for condition in ("manual", "assisted"):
            assert Counter(pilot.gold()[r["id"]] for r in rows if r["condition"] == condition) == {
                "clean": 2,
                "defect": 2,
            }
        for index, row in enumerate(rows):
            counts[row["id"], row["condition"]] += 1
            positions[row["id"], index] += 1
    assert set(counts.values()) == {8}
    assert set(positions.values()) == {2}
    with pytest.raises(ValueError):
        pilot.schedule(-1)


def test_projects_are_real_and_tool_detects_designed_controls(tmp_path: Path) -> None:
    for pair in range(4):
        for variant in range(2):
            folder = tmp_path / pilot.case_id(pair, variant)
            folder.mkdir()
            for name, content in pilot.case_files(pair, variant).items():
                (folder / name).write_text(content, encoding="utf-8")
            assert load_project_manifest(folder / "reprocheck.json")["experiments"]
            report = run_audit(
                report_path=folder / "report.md",
                metrics_path=folder / "metrics.json",
                predictions_path=folder / "predictions.csv",
                train_path=folder / "train.csv",
                test_path=folder / "test.csv",
                label_column="label",
                identity_columns=["id"],
            )
            assert report.parameters["prediction_alignment"]["status"] == "verified"
            assert report.status == ("needs_review" if variant else "passed")


def test_packet_is_blinded_and_archives_match(tmp_path: Path) -> None:
    root = tmp_path / "master"
    pilot.prepare(root)
    key = root / "coordinator/key.json"
    packet = tmp_path / "reviewer"
    pilot.issue(key, packet, "test-code", 0, "test approval")
    html = (packet / "reviewer.html").read_text(encoding="utf-8")
    embedded = json.loads(html.split("const packet = ", 1)[1].split(";\n", 1)[0])
    assert set(embedded) == {
        "schema",
        "code",
        "preview",
        "assignments",
        "artifact_sha256",
        "page_template_sha256",
        "sha256",
    }
    assert all(set(row) == {"id", "condition"} for row in embedded["assignments"])
    assert '"cases":' not in html and '"issued":' not in html
    assert not (packet / "key.json").exists()
    assert not (packet / "pilot.py").exists()
    for cid, hashes in embedded["artifact_sha256"].items():
        with zipfile.ZipFile(packet / "cases" / f"{cid}.zip") as archive:
            assert set(archive.namelist()) == set(hashes)
            for name, expected in hashes.items():
                raw = archive.read(name)
                assert raw == (packet / "cases" / cid / name).read_bytes()
                assert hashlib.sha256(raw).hexdigest() == expected
    with pytest.raises(ValueError):
        pilot.issue(key, tmp_path / "duplicate", "test-code", 1, "test approval")
    with pytest.raises(ValueError):
        pilot.issue(key, tmp_path / "unapproved", "next", 1, "")


def test_scoring_designed_fixture_and_rejections(tmp_path: Path) -> None:
    root = tmp_path / "master"
    pilot.prepare(root)
    key = root / "coordinator/key.json"
    assert pilot.score(key, [])["participants_completed"] == 0
    pilot.issue(key, tmp_path / "packet", "fixture", 0, "fixture approval")
    record = pilot.key_read(key)["issued"]["fixture"]
    answers = [
        {"id": r["id"], "verdict": pilot.gold()[r["id"]], "seconds": 10, "confidence": 4}
        for r in pilot.schedule(0)
    ]
    # Deliberately introduce one false alarm and one abstention in this synthetic fixture.
    clean = next(i for i, a in enumerate(answers) if a["verdict"] == "clean")
    answers[clean]["verdict"] = "defect"
    defect = next(i for i, a in enumerate(answers) if a["verdict"] == "defect" and i != clean)
    answers[defect]["verdict"] = "abstain"
    response = {
        "schema": pilot.SCHEMA,
        "code": "fixture",
        "preview": False,
        "packet_sha256": record["packet_sha256"],
        "consent": True,
        "independent": True,
        "responses": answers,
    }
    path = tmp_path / "fixture.json"
    pilot.dump(path, response)
    result = pilot.score(key, [path])
    assert result["participants_completed"] == 1
    assert sum(c["false_alarms"] for c in result["conditions"].values()) == 1
    assert sum(c["abstentions"] for c in result["conditions"].values()) == 1
    with pytest.raises(ValueError, match="duplicate"):
        pilot.score(key, [path, path])
    for field, value in (
        ("consent", False),
        ("independent", False),
        ("preview", True),
        ("packet_sha256", "bad"),
        ("responses", []),
    ):
        pilot.dump(path, {**response, field: value})
        with pytest.raises(ValueError):
            pilot.score(key, [path])
    for seconds in (0, -1, float("nan"), True):
        altered = [dict(a) for a in answers]
        altered[0]["seconds"] = seconds
        pilot.dump(path, {**response, "responses": altered})
        with pytest.raises(ValueError, match="duration"):
            pilot.score(key, [path])


def test_preview_and_key_tamper_rejected(tmp_path: Path) -> None:
    root = tmp_path / "master"
    pilot.prepare(root)
    key = root / "coordinator/key.json"
    pilot.issue(key, tmp_path / "preview", "PREVIEW", 0, "", preview=True)
    assert not pilot.key_read(key)["issued"]
    payload = pilot.read(key)
    payload["cases"].clear()
    pilot.dump(key, payload)
    with pytest.raises(ValueError, match="key"):
        pilot.score(key, [])
