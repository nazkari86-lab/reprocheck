from __future__ import annotations

import json
from fractions import Fraction
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from reprocheck.certificate import digest_payload, verify_certificate_file
from reprocheck.cli import main
from reprocheck.paired import Margins, exact_p, significance_level
from reprocheck.paired_certificate import (
    _commit,
    issue,
    load_outcomes,
    read_partial,
    verify,
)
from reprocheck.paired_missing import PartialPairs
from reprocheck.signing import generate_keypair, sign_certificate, verify_certificate_signature
from reprocheck.web import app


DEMO = Path(__file__).parents[1] / "src/reprocheck/demo_data/paired-boolq.csv"


def test_exact_cutoff_and_input_contract():
    m = Margins(100, 80, 70)
    cut = m.threshold(Fraction(1, 20))
    assert cut == 65 and m.bounds() == (50, 70)
    assert m.minimum(cut, True) == (0, 15)
    assert m.minimum(cut, False) == (1, 6)
    assert m.decide(cut, (14, 5, 0, 0)) == "undetermined"
    assert m.decide(cut, (15, 5, 0, 0)) == "reject"
    assert m.decide(cut, (14, 6, 0, 0)) == "retain"
    assert m.threshold(m.p(cut)) == cut
    assert exact_p(0, 0) == exact_p(401, 402) == 1
    assert exact_p(6, 0) == Fraction(1, 32)
    for bad in ("1", "-0.1", "1e-2", "0.0", ".05", "0.1234567899", "nan"):
        with pytest.raises(ValueError):
            significance_level(bad)
    for counts in ((0, 0, 0), (3, 4, 0), (20_001, 1, 1), (3, True, 2)):
        with pytest.raises(ValueError):
            Margins(*counts)
    with pytest.raises(ValueError):
        m.bounds((0, 0, 0, -1))
    with pytest.raises(ValueError):
        m.bounds((32, 0, 0, 69))
    with pytest.raises(ValueError):
        m.threshold(Fraction(1))


def test_bundle_signing_round_trip(tmp_path, capsys):
    folder = tmp_path / "comparison"
    args = [
        "compare",
        "--scores",
        str(DEMO),
        "--context",
        "<script>BoolQ</script>",
        "--output-dir",
        str(folder),
    ]
    assert main(args) == 0
    assert main(args) == 2
    capsys.readouterr()
    html = (folder / "review.html").read_text()
    assert "5 rows settle" in html and "&lt;script&gt;BoolQ" in html
    anchor = folder / "anchor.json"
    witness = folder / "witness.json"
    check = ["verify-comparison", "--anchor", str(anchor), "--witness", str(witness)]
    assert main(check) == 0
    result = json.loads(capsys.readouterr().out)
    assert result["certified"]["p_max"] == pytest.approx(0.04913864)
    assert result["margins_only"]["decision"] == "undetermined"
    assert result["opened_cells"] == [5, 0, 0, 0]
    assert (
        main(["compare-bounds", "--items", "1000", "--correct-a", "894", "--correct-b", "863"]) == 0
    )
    assert json.loads(capsys.readouterr().out) == result["margins_only"]
    private, public, sig = (tmp_path / s for s in ("private.pem", "public.pem", "signature.json"))
    password = b"test key only - no production use"
    generate_keypair(private, public, password)
    sign_certificate(anchor, private, sig, password)
    assert verify_certificate_signature(anchor, sig, public) == []
    assert verify_certificate_file(anchor, tmp_path)
    certificate = json.loads(anchor.read_text())
    certificate["a"] += 1
    anchor.write_text(json.dumps(certificate))
    assert verify_certificate_file(anchor)
    assert main(check) == 1
    certificate["certificate_sha256"] = digest_payload(certificate)
    anchor.write_text(json.dumps(certificate))
    assert verify_certificate_signature(anchor, sig, public)
    assert main(check) == 1


def test_commitment_and_minimality():
    codes = load_outcomes(DEMO, None, None)
    anchor, w = issue(codes, "0.05", "BoolQ")
    assert issue(codes, "0.05", "BoolQ")[0]["root"] != anchor["root"]
    for patch in [
        {"decision": "retain"},
        {"frontier": []},
        {"frontier": [*w["frontier"], "00" * 32]},
        {"frontier": ["00" * 32] + w["frontier"][1:]},
        {"rows": [w["rows"][0]] * 5},
        {"rows": [[1, False, "0" * 32]]},
        {"rows": [[1, 2]]},
        {"rows": [[1, 2, "bad"]]},
        {"rows": [[w["rows"][0][0], 1, w["rows"][0][2]], *w["rows"][1:]]},
        {"rows": [], "frontier": []},
    ]:
        with pytest.raises(ValueError):
            verify(anchor, {**w, **patch})
    for invalid in ({}, {**anchor, "context": " "}):
        with pytest.raises(ValueError):
            verify(invalid, w)
    with pytest.raises(ValueError):
        issue(bytes([4]), "0.05", "invalid")
    extra = {i for i, c in enumerate(codes) if c == 0}
    root, rows, frontier = _commit(codes, extra)
    anchor["root"] = root
    anchor["certificate_sha256"] = digest_payload(anchor)
    with pytest.raises(ValueError, match="redundant"):
        verify(
            anchor,
            {
                **w,
                "rows": rows,
                "frontier": frontier,
                "anchor_sha256": anchor["certificate_sha256"],
            },
        )


def test_both_decisions_odd_levels_zero_disclosures_and_ties():
    for codes, expected in [
        (bytes([3] * 60 + [2] * 20 + [1] * 10 + [0] * 11), "retain"),
        (bytes([3] * 70 + [2] * 10 + [0] * 21), "reject"),
        (bytes([3] * 13), "retain"),
        (bytes([2] * 15), "reject"),
    ]:
        anchor, w = issue(codes, "0.05", "x")
        result = verify(anchor, w)
        assert result["certified"]["decision"] == expected
        assert bool(w["rows"]) == (len(codes) == 101)


def test_keyed_predictions_and_invalid_inputs(tmp_path):
    a = tmp_path / "a.csv"
    b = tmp_path / "b.csv"
    a.write_text("item_id,y_true,y_pred\nx,T,T\ny,F,F\n")
    b.write_text("sample_id,y_true,y_pred\ny,F,T\nx,T,T\n")
    assert load_outcomes(None, a, b) == bytes([3, 2])
    for data in (
        "item_id,y_true,y_pred\nx,T,T\ny,T,T\n",
        "item_id,y_true,y_pred\nx,T,T\n",
        "item_id,y_true,y_pred\nx,T,T\nx,T,F\n",
        "item_id,y_true,y_pred\nx,T,\n",
        "item_id,y_true,y_pred\n",
        "item_id,y_true,y_pred,y_pred\nx,T,T,F\n",
    ):
        b.write_text(data)
        with pytest.raises(ValueError):
            load_outcomes(None, a, b)
    with pytest.raises(ValueError):
        load_outcomes(a, a, b)
    b.write_text("sample_id,correct_a,correct_b\nx,1,a\n")
    with pytest.raises(ValueError):
        load_outcomes(b, None, None)
    with pytest.raises(ValueError):
        read_partial(b)


def test_partial_pairs_and_cli(tmp_path, capsys):
    path = tmp_path / "missing.csv"
    path.write_text("item_id,correct_a,correct_b\na,1,?\nb,?,1\nc,?,?\nd,1,0\n")
    assert main(["compare-missing", "--scores", str(path)]) == 0
    result = json.loads(capsys.readouterr().out)
    assert result["correct_count_difference"] == [-1, 3] and result["missing_pairs"] == 3
    assert result["decision"] == "retain"
    for left, right in [(1, 0), (0, 1)]:
        known = [(left, right)] * 6
        assert PartialPairs.from_rows(known).analyze("0.05")["decision"] == "reject"
        assert (
            PartialPairs.from_rows(known + [(None, None)]).analyze("0.05")["decision"]
            == "undetermined"
        )
    for bad in ([], [(2, None)]):
        with pytest.raises(ValueError):
            PartialPairs.from_rows(bad)


def test_web_input_and_demo():
    client = TestClient(app)
    assert "5 rows settle" in client.get("/compare/demo").text
    for csv_data, status in [
        (DEMO.read_bytes(), 200),
        (b"item_id,correct_a,correct_b\nx,1,?\n", 400),
    ]:
        response = client.post(
            "/compare", data={"context": "a vs b"}, files={"scores": ("pair.csv", csv_data)}
        )
        assert response.status_code == status


def test_linked_audits(tmp_path):
    left, right, a, b, output = (
        tmp_path / name for name in ("a.csv", "b.csv", "a.md", "b.md", "bundle")
    )
    left.write_text("item_id,y_true,y_pred\n1,no,no\n2,yes,yes\n")
    right.write_text("item_id,y_true,y_pred\n2,yes,no\n1,no,no\n")
    a.write_text("Accuracy: 100%")
    b.write_text("Accuracy: 50%")
    options = [
        "compare",
        "--left",
        str(left),
        "--right",
        str(right),
        "--reports",
        str(a),
        str(b),
        "--context",
        "a vs b",
        "--output-dir",
        str(output),
    ]
    assert main(options) == 0
    paths = [str(output / "audit-a.json"), str(output / "audit-b.json")]
    check = [
        "verify-comparison",
        "--anchor",
        str(output / "anchor.json"),
        "--witness",
        str(output / "witness.json"),
        "--audits",
    ]
    assert main(check + paths) == 0
    assert main(check + paths[::-1]) == 1
    a.write_text("Accuracy: 50%")
    bad = tmp_path / "bad"
    assert main(options[:-1] + [str(bad)]) == 2 and not bad.exists()
    assert (
        main(["compare", "--scores", str(DEMO), "--context", "demo", "--reports", str(a), str(b)])
        == 2
    )
