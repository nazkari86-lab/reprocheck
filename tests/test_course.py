import json
from pathlib import Path

from fastapi import FastAPI
from fastapi.testclient import TestClient

from reprocheck.audit import run_audit
from reprocheck.course import MAX_BYTES, router

app = FastAPI()
app.include_router(router)
client = TestClient(app)


def test_course_languages_and_invalid_language():
    for lang, title in (("en", "Classroom triage"), ("ru", "Проверка работ")):
        response = client.get(f"/course?lang={lang}")
        assert response.status_code == 200
        assert title in response.text
        assert f'lang="{lang}"' in response.text
        assert "/studio?lang=" + lang in response.text
    assert client.get("/course?lang=xx").status_code == 422


def test_demo_runs_real_audits():
    response = client.get("/course/api/demo")
    assert response.status_code == 200
    rows = response.json()["rows"]
    assert [row["status"] for row in rows] == ["passed", "needs_review"]
    assert all(row["integrity"] == "valid" for row in rows)
    assert rows[1]["findings"] > rows[0]["findings"]


def test_triage_verifies_checksum_and_handles_invalid_json(tmp_path: Path):
    report = tmp_path / "report.md"
    predictions = tmp_path / "predictions.csv"
    report.write_text("Accuracy: 100%", encoding="utf-8")
    predictions.write_text("y_true,y_pred\nA,A\n", encoding="utf-8")
    result = run_audit(report_path=report, predictions_path=predictions)
    valid = result.to_dict()
    tampered = dict(valid, status="needs_review")
    response = client.post(
        "/course/api/triage",
        files=[
            ("files", ("valid.json", json.dumps(valid), "application/json")),
            ("files", ("tampered.json", json.dumps(tampered), "application/json")),
            ("files", ("bad.json", "{", "application/json")),
        ],
    )
    assert response.status_code == 200
    assert [row["integrity"] for row in response.json()["rows"]] == ["valid", "invalid", "invalid"]


def test_triage_limits():
    response = client.post(
        "/course/api/triage",
        files=[("files", ("x.json", "{}", "application/json")) for _ in range(21)],
    )
    assert response.status_code == 400
    response = client.post(
        "/course/api/triage",
        files=[("files", ("large.json", b"x" * (MAX_BYTES + 1), "application/json"))],
    )
    assert response.status_code == 413
