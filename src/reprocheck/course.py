"""Local classroom triage of audit certificates."""

from __future__ import annotations

import json
import tempfile
from pathlib import Path
from typing import Any, Literal

from fastapi import APIRouter, File, HTTPException, Request, UploadFile
from fastapi.templating import Jinja2Templates
from starlette.concurrency import run_in_threadpool

from .audit import run_audit
from .certificate import verify_certificate_file

router = APIRouter()
templates = Jinja2Templates(directory=Path(__file__).parent / "templates")
MAX_FILES = 20
MAX_BYTES = 4 * 1024 * 1024

COPY = {
    "en": {
        "brand": "ReproCheck",
        "studio": "Open Studio",
        "course": "Course workspace",
        "title": "Classroom triage",
        "intro": "Review a class set of audit certificates in one local workspace.",
        "scope_title": "What this checks",
        "scope": "Checks certificate structure and SHA-256 integrity. It does not authenticate the author or recheck the source artifacts.",
        "input_title": "Add audit certificates",
        "input_detail": "Choose up to 20 ReproCheck audit JSON files, each at most 4 MB.",
        "files": "Audit JSON files",
        "run": "Review certificates",
        "demo": "Load two sample audits",
        "privacy": "Files are sent to this server for verification and discarded after the request.",
        "results": "Review queue",
        "empty": "No certificates reviewed yet.",
        "export": "Download CSV",
        "file": "Certificate",
        "integrity": "Integrity",
        "status": "Audit status",
        "claims": "Claims",
        "findings": "Findings",
        "valid": "Valid checksum",
        "invalid": "Invalid",
        "passed": "Passed",
        "needs_review": "Needs review",
        "unknown": "Unknown",
        "busy": "Reviewing certificates…",
        "done": "Review complete",
        "error": "Could not review files. Check the file limits and try again.",
        "select": "Select at least one JSON file.",
        "sample": "Sample audits are generated locally from example inputs.",
        "invalid_detail": "Certificate could not be verified.",
        "valid_detail": "Checksum and schema verified",
        "queue": "Review results",
        "language": "Language",
        "skip": "Skip to workspace",
    },
    "ru": {
        "brand": "ReproCheck",
        "studio": "Открыть Studio",
        "course": "Учебная мастерская",
        "title": "Проверка работ",
        "intro": "Просмотрите сертификаты аудита всей группы в одной мастерской.",
        "scope_title": "Границы проверки",
        "scope": "Проверяет структуру сертификата и SHA-256. Авторство и исходные файлы не проверяются.",
        "input_title": "Добавьте сертификаты",
        "input_detail": "Выберите до 20 файлов ReproCheck JSON, каждый не больше 4 МБ.",
        "files": "JSON-сертификаты",
        "run": "Проверить сертификаты",
        "demo": "Загрузить два примера",
        "privacy": "Файлы передаются этому серверу для проверки и удаляются после запроса.",
        "results": "Очередь проверки",
        "empty": "Сертификаты пока не проверены.",
        "export": "Скачать CSV",
        "file": "Сертификат",
        "integrity": "Целостность",
        "status": "Статус аудита",
        "claims": "Утверждения",
        "findings": "Замечания",
        "valid": "Сумма совпала",
        "invalid": "Недействителен",
        "passed": "Пройден",
        "needs_review": "Нужна проверка",
        "unknown": "Неизвестно",
        "busy": "Проверяем сертификаты…",
        "done": "Проверка завершена",
        "error": "Не удалось проверить файлы. Проверьте ограничения и повторите.",
        "select": "Выберите хотя бы один JSON-файл.",
        "sample": "Примеры созданы локально из учебных данных.",
        "invalid_detail": "Не удалось проверить сертификат.",
        "valid_detail": "Структура и сумма проверены",
        "queue": "Результаты проверки",
        "language": "Язык",
        "skip": "Перейти к мастерской",
    },
}


@router.get("/course")
def course_page(request: Request, lang: Literal["en", "ru"] = "en"):
    return templates.TemplateResponse(
        request=request, name="course.html", context={"lang": lang, "t": COPY[lang]}
    )


def _review_certificate(path: Path, filename: str) -> dict[str, Any]:
    errors = verify_certificate_file(path)
    try:
        payload = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, UnicodeDecodeError, json.JSONDecodeError):
        payload = None
    valid = (
        not errors
        and isinstance(payload, dict)
        and payload.get("schema_version") == "1.2"
        and payload.get("status") in {"passed", "needs_review"}
    )
    if not valid:
        return {
            "filename": filename,
            "integrity": "invalid",
            "status": "unknown",
            "claims": None,
            "findings": None,
            "certificate_sha256": None,
        }
    assert isinstance(payload, dict)
    return {
        "filename": filename,
        "integrity": "valid",
        "status": payload["status"],
        "claims": len(payload["claims"]),
        "findings": len(payload["findings"]),
        "certificate_sha256": payload["certificate_sha256"],
    }


@router.post("/course/api/triage")
async def triage(files: list[UploadFile] = File(...)) -> dict[str, Any]:
    if not 1 <= len(files) <= MAX_FILES:
        raise HTTPException(400, "Choose between 1 and 20 JSON files")
    rows = []
    with tempfile.TemporaryDirectory(prefix="reprocheck-course-") as directory:
        for index, upload in enumerate(files):
            filename = (upload.filename or "certificate.json").replace("\\", "/").split("/")[-1]
            filename = filename[:200] or "certificate.json"
            path = Path(directory) / f"{index}.json"
            content = await upload.read(MAX_BYTES + 1)
            if len(content) > MAX_BYTES:
                raise HTTPException(413, "Certificate exceeds 4 MB")
            path.write_bytes(content)
            rows.append(await run_in_threadpool(_review_certificate, path, filename))
    return {"rows": rows}


@router.get("/course/api/demo")
def course_demo() -> dict[str, Any]:
    rows = []
    with tempfile.TemporaryDirectory(prefix="reprocheck-course-demo-") as directory:
        root = Path(directory)
        report, train, test, predictions = (
            root / name for name in ("report.md", "train.csv", "test.csv", "predictions.csv")
        )
        report.write_text("Accuracy: 100%\n", encoding="utf-8")
        train.write_text("id,label\ntrain,A\n", encoding="utf-8")
        test.write_text("id,label\n1,A\n2,B\n", encoding="utf-8")
        for name, truth in (("aligned", "B"), ("conflicting", "A")):
            predictions.write_text(
                f"id,y_true,y_pred\n1,A,A\n2,{truth},{truth}\n", encoding="utf-8"
            )
            result = run_audit(
                report_path=report,
                train_path=train,
                test_path=test,
                predictions_path=predictions,
                label_column="label",
            )
            certificate = root / f"{name}.json"
            certificate.write_text(json.dumps(result.to_dict()), encoding="utf-8")
            rows.append(_review_certificate(certificate, certificate.name))
    return {"rows": rows, "sample": True}
