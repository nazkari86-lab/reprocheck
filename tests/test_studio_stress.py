import json

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from reprocheck import link_bounds
from reprocheck.studio import LINK_EXAMPLE, PROOF_LIMIT, router

app = FastAPI()
app.include_router(router)
client = TestClient(app)


def test_example_download_and_stress():
    response = client.get("/api/studio/link-example")
    assert response.content == b"block,a,b,accepted\nfixed,1,0,1\nunknown,0,0,0\nunknown,1,1,1\n"
    assert response.content == LINK_EXAMPLE
    assert "attachment" in response.headers["content-disposition"]
    result = client.post(
        "/api/studio/link-stress", files={"file": ("example.csv", response.content)}
    )
    assert result.status_code == 200
    data = result.json()
    assert (data["blocks"], data["rows"], data["retained"]) == (2, 3, 3)
    assert data["first_loss"] == 1
    assert [p["k"] for p in data["curve"]] == [0, 1, 2]
    assert [(p["min_gap"], p["max_gap"]) for p in data["curve"]][:2] == [(1, 1), (-1, 3)]
    assert data["curve"][0]["order"] == "a_always_ahead"
    assert data["curve"][1]["order"] == "both_leads_possible"


def test_verify_uses_certificate_without_optimizer(monkeypatch):
    result = client.post("/api/studio/link-bounds", files={"file": ("example.csv", LINK_EXAMPLE)})
    proof = json.dumps(result.json()["certificate"]).encode()

    def forbidden(*args, **kwargs):
        pytest.fail("Verification invoked the optimizer")

    monkeypatch.setattr(link_bounds, "endpoint", forbidden)
    files = {"file": ("example.csv", LINK_EXAMPLE), "proof": ("proof.json", proof)}
    checked = client.post("/api/studio/link-verify", files=files)
    assert checked.status_code == 200
    assert checked.json()["status"] == "verified"
    assert checked.json()["min_gap"] == 1
    files["file"] = ("other.csv", LINK_EXAMPLE + b"other,1,0,1\n")
    assert client.post("/api/studio/link-verify", files=files).status_code == 422
    files["file"] = ("example.csv", LINK_EXAMPLE)
    files["proof"] = ("proof.json", b"not json")
    assert client.post("/api/studio/link-verify", files=files).status_code == 422


def test_proof_upload_limit():
    response = client.post(
        "/api/studio/link-verify",
        files={
            "file": ("example.csv", LINK_EXAMPLE),
            "proof": ("proof.json", b"x" * (PROOF_LIMIT + 1)),
        },
    )
    assert response.status_code == 413


@pytest.mark.parametrize("route", ["link-stress", "link-verify"])
def test_link_workload_limits(route):
    files = {"file": ("too-many.csv", b"block,a,b,accepted\n" + b"x,1,0,1\n" * 33)}
    if route == "link-verify":
        files["proof"] = ("proof.json", b"{}")
    assert client.post("/api/studio/" + route, files=files).status_code == 422
