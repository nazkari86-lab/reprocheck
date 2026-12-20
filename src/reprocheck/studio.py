"""Local evidence review and research tools for the Studio interface."""

from __future__ import annotations

import csv
import io
import json
from collections import Counter
from pathlib import Path
from tempfile import TemporaryDirectory

from fastapi import APIRouter, File, Form, HTTPException, Request, UploadFile
from fastapi.responses import HTMLResponse, Response
from fastapi.templating import Jinja2Templates
from starlette.concurrency import run_in_threadpool

from .audit import run_audit
from .class_audit import audit_csv
from .link_bounds import link_csv

router = APIRouter()
templates = Jinja2Templates(directory=Path(__file__).parent / "templates")
LAB_LIMIT = 24_000_000
LINK_LIMIT = 16_000_000
PROOF_LIMIT = 32_000_000
LINK_EXAMPLE = b"block,a,b,accepted\nfixed,1,0,1\nunknown,0,0,0\nunknown,1,1,1\n"


@router.get("/studio", response_class=HTMLResponse)
def studio(request: Request, lang: str = "en"):
    return templates.TemplateResponse(
        request=request, name="studio.html", context={"lang": "ru" if lang == "ru" else "en"}
    )


def demo_report(corrected: bool = False, conflict: bool = False) -> dict:
    """Run the same audit engine on a deliberately inconsistent, local example."""
    with TemporaryDirectory(prefix="reprocheck-studio-") as directory:
        root = Path(directory)
        files = {
            "report.md": (
                "# Glacier classifier\n\nTest accuracy: 75%.\nMacro F1: 0.7333.\n"
                if corrected
                else "# Glacier classifier\n\nTest accuracy: 25%.\nMacro F1: 0.90.\n"
            ),
            "predictions.csv": "id,y_true,y_pred\na,0,0\nb,0,1\nc,1,1\nd,1,1\n",
            "train.csv": "id,label\nz,0\na,0\n",
            "test.csv": "id,label\na,0\nb,0\nc,1\nd,1\n",
        }
        if conflict:
            # Change labels for a and d. Only c remains correct.
            files["test.csv"] = "id,label\na,1\nb,0\nc,1\nd,0\n"
            files["train.csv"] = "id,label\nz,0\ny,1\n"
            files["report.md"] = "Accuracy: 75%.\n"
        for name, content in files.items():
            (root / name).write_text(content, encoding="utf-8")
        return run_audit(
            report_path=root / "report.md",
            predictions_path=root / "predictions.csv",
            train_path=root / "train.csv",
            test_path=root / "test.csv",
            label_column="label",
            identity_columns=["id"],
            average="macro",
        ).to_dict()


@router.post("/api/studio/demo")
async def studio_demo(corrected: bool = False, conflict: bool = False):
    return await run_in_threadpool(demo_report, corrected, conflict)


async def _lab_data(upload: UploadFile, limit: int = LAB_LIMIT) -> bytes:
    data = await upload.read(limit + 1)
    if len(data) > limit:
        raise HTTPException(413, "File exceeds the Studio upload limit.")
    return data


def _class_result(data: bytes, classes: int) -> dict:
    with TemporaryDirectory(prefix="reprocheck-class-") as directory:
        path = Path(directory) / "classes.csv"
        path.write_bytes(data)
        return audit_csv(path, classes)


@router.post("/api/studio/class-audit")
async def studio_class_audit(file: UploadFile = File(...), classes: int = Form(...)):
    data = await _lab_data(file)
    try:
        return await run_in_threadpool(_class_result, data, classes)
    except (ValueError, UnicodeError, csv.Error) as error:
        raise HTTPException(422, str(error)) from error


def _link_limits(data: bytes) -> None:
    # Apply the same interactive limits before solving or checking a proof.
    rows = csv.reader(io.StringIO(data.decode("utf-8-sig"), newline=""), strict=True)
    next(rows, None)
    counts: Counter[str] = Counter()
    for index, row in enumerate(rows):
        if index >= 2000 or not row:
            raise ValueError("Studio supports up to 2,000 rows.")
        counts[row[0]] += 1
        if counts[row[0]] > 32:
            raise ValueError("Studio supports up to 32 rows per block.")


def _link_result(data: bytes) -> dict:
    _link_limits(data)
    with TemporaryDirectory(prefix="reprocheck-link-") as directory:
        root = Path(directory)
        path, proof = root / "link.csv", root / "proof.json"
        path.write_bytes(data)
        result = link_csv(path, proof, checking=False)
        result["certificate"] = json.loads(proof.read_text(encoding="utf-8"))
        return result


def _verify_link(data: bytes, certificate: bytes) -> dict:
    _link_limits(data)
    with TemporaryDirectory(prefix="reprocheck-verify-") as directory:
        root = Path(directory)
        path, proof = root / "link.csv", root / "proof.json"
        path.write_bytes(data)
        proof.write_bytes(certificate)
        return link_csv(path, proof, checking=True)


def _stress_result(data: bytes) -> dict:
    from .link_stress import stress_csv

    _link_limits(data)
    with TemporaryDirectory(prefix="reprocheck-stress-") as directory:
        path = Path(directory) / "link.csv"
        path.write_bytes(data)
        return stress_csv(path)


@router.get("/api/studio/link-example")
def studio_link_example():
    return Response(
        LINK_EXAMPLE,
        media_type="text/csv",
        headers={"Content-Disposition": 'attachment; filename="link-example.csv"'},
    )


@router.post("/api/studio/link-verify")
async def studio_link_verify(file: UploadFile = File(...), proof: UploadFile = File(...)):
    data = await _lab_data(file, LINK_LIMIT)
    certificate = await _lab_data(proof, PROOF_LIMIT)
    try:
        return await run_in_threadpool(_verify_link, data, certificate)
    except (ValueError, UnicodeError, csv.Error) as error:
        raise HTTPException(422, str(error)) from error


@router.post("/api/studio/link-stress")
async def studio_link_stress(file: UploadFile = File(...)):
    data = await _lab_data(file, LINK_LIMIT)
    try:
        return await run_in_threadpool(_stress_result, data)
    except (ValueError, UnicodeError, csv.Error) as error:
        raise HTTPException(422, str(error)) from error


@router.post("/api/studio/link-bounds")
async def studio_link_bounds(file: UploadFile = File(...)):
    data = await _lab_data(file, LINK_LIMIT)
    try:
        return await run_in_threadpool(_link_result, data)
    except (ValueError, UnicodeError, csv.Error) as error:
        raise HTTPException(422, str(error)) from error
