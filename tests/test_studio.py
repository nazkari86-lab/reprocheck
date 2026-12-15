import json

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from reprocheck.link_bounds import link_csv
from reprocheck.studio import LAB_LIMIT, demo_report, router

app = FastAPI()
app.include_router(router)
client = TestClient(app)


@pytest.mark.parametrize(("query", "lang"), [("", "en"), ("?lang=ru", "ru"), ("?lang=other", "en")])
def test_studio_language(query, lang):
    response = client.get("/studio" + query)
    assert response.status_code == 200
    assert f'<html lang="{lang}">' in response.text
    assert 'id="audit-form"' in response.text
    assert 'id="lab-panel"' in response.text
    assert 'href="/course"' in response.text


def test_demo_is_a_real_audit_and_correction_leaves_overlap():
    response = client.post("/api/studio/demo")
    assert response.status_code == 200
    report = response.json()
    claims = {entry["claim"]["metric"]: entry for entry in report["claims"]}
    assert claims["accuracy"]["claim"]["value"] == 0.25
    assert claims["accuracy"]["observed"] == 0.75
    assert claims["macro_f1"]["observed"] == pytest.approx(0.7333333333)
    assert claims["macro_f1"]["status"] == "mismatch"
    assert report["leakage"]["exact_overlap_test_rows"] == 1
    assert report["leakage"]["test_rows"] == 4
    assert report["evidence_graph"]["edges"]
    assert len(report["certificate_sha256"]) == 64

    corrected = client.post("/api/studio/demo?corrected=true").json()
    assert all(c["status"] == "verified" for c in corrected["claims"])
    assert corrected["status"] == "needs_review"
    assert corrected["leakage"]["exact_overlap_test_rows"] == 1


def test_demo_is_available_without_http():
    assert demo_report()["status"] == "needs_review"


def test_class_audit():
    data = b"item_id,reference,one_based,literal\na,0,1,0\nb,1,2,1\nc,2,3,2\n"
    response = client.post(
        "/api/studio/class-audit", files={"file": ("classes.csv", data)}, data={"classes": "3"}
    )
    assert response.status_code == 200
    result = response.json()
    assert result["reference_base"] == 0
    assert result["column_bases"] == [1, 0]
    assert result["candidates"][0]["offset"] == -1
    assert result["candidates"][0]["hits"] == [0, 3]
    assert len(result["sha256"]) == 64


def test_class_audit_invalid_and_oversized():
    response = client.post(
        "/api/studio/class-audit", files={"file": ("bad.csv", b"bad")}, data={"classes": "3"}
    )
    assert response.status_code == 422
    response = client.post(
        "/api/studio/class-audit",
        files={"file": ("big.csv", b"x" * (LAB_LIMIT + 1))},
        data={"classes": "3"},
    )
    assert response.status_code == 413


def test_link_bounds_certificate_checks(tmp_path):
    data = b"block,a,b,accepted\nx,0,1,0\nx,1,0,1\n"
    response = client.post("/api/studio/link-bounds", files={"file": ("link.csv", data)})
    assert response.status_code == 200
    result = response.json()
    assert result["min_gap"] <= result["max_gap"]
    source, proof = tmp_path / "link.csv", tmp_path / "proof.json"
    source.write_bytes(data)
    proof.write_text(json.dumps(result["certificate"]), encoding="utf-8")
    checked = link_csv(source, proof, checking=True)
    assert checked["status"] == "verified"
    assert checked["min_gap"] == result["min_gap"]
    assert checked["max_gap"] == result["max_gap"]


@pytest.mark.parametrize(
    "data",
    [
        b"wrong,header\nx,0,1,0\n",
        b"block,a,b,accepted\nx,0,1,0\n" + b"x,0,1,0\n" * 32,
        b"block,a,b,accepted\n" + b"x,0,1,0\n" * 2001,
        b"\xff",
    ],
)
def test_link_bounds_rejects_invalid_or_excessive_input(data):
    response = client.post("/api/studio/link-bounds", files={"file": ("link.csv", data)})
    assert response.status_code == 422


def test_wrong_truth_is_not_evidence():
    report = client.post("/api/studio/demo?conflict=true").json()
    assert report["parameters"]["prediction_alignment"]["truth_conflicts"] == 2
    assert report["status"] == "needs_review"
    assert report["claims"][0]["status"] == "no_evidence"
    assert report["leakage"]["exact_overlap_test_rows"] == 0
