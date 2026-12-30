import json
import os
from pathlib import Path

from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile
from sqlalchemy.orm import Session

from relion_api.db.session import get_db
from relion_api.services.normalizer import normalize_json_report, normalize_junit_xml
from relion_api.services.persistence import persist_report

router = APIRouter(tags=["ingestion"])
ALLOWED_SUFFIXES = {".json", ".xml"}


def _max_upload_bytes() -> int:
    try:
        limit_mb = int(os.getenv("RELION_MAX_UPLOAD_MB", "25"))
    except ValueError as exc:
        raise HTTPException(500, "RELION_MAX_UPLOAD_MB must be a positive integer.") from exc
    if limit_mb < 1:
        raise HTTPException(500, "RELION_MAX_UPLOAD_MB must be a positive integer.")
    return limit_mb * 1024 * 1024


def _normalise(raw: bytes, suffix: str, filename: str):
    if suffix == ".json":
        return normalize_json_report(json.loads(raw), filename=filename)
    return normalize_junit_xml(raw, filename=filename)


async def _read_upload(file: UploadFile) -> tuple[str, bytes]:
    suffix = Path(file.filename or "").suffix.lower()
    if suffix not in ALLOWED_SUFFIXES:
        raise HTTPException(415, "Supported report formats: JSON and JUnit XML.")
    max_bytes = _max_upload_bytes()
    raw = await file.read(max_bytes + 1)
    if len(raw) > max_bytes:
        raise HTTPException(413, f"Report exceeds the {max_bytes // (1024 * 1024)} MB upload limit.")
    return suffix, raw


@router.post("/ingestions/preview")
async def preview_report(file: UploadFile = File(...)) -> dict:
    suffix, raw = await _read_upload(file)
    try:
        report = _normalise(raw, suffix, file.filename or "report")
    except (ValueError, TypeError) as exc:
        raise HTTPException(422, f"Could not parse report: {exc}") from exc
    return {"status": "preview", "source_type": "manual_upload", "original_filename": file.filename,
            "report": report.model_dump(mode="json")}


@router.post("/ingestions")
async def ingest_report(
    file: UploadFile = File(...),
    data_class: str = Form(default="real"),
    environment: str = Form(default="development"),
    db: Session = Depends(get_db),
) -> dict:
    if data_class not in {"real", "synthetic", "benchmark"}:
        raise HTTPException(422, "data_class must be real, synthetic or benchmark.")
    if data_class != "real" and os.getenv("RELION_ALLOW_NON_REAL_INGESTION", "false").lower() != "true":
        raise HTTPException(403, "Non-real data ingestion is disabled in this environment.")
    if environment not in {"development", "staging", "production"}:
        raise HTTPException(422, "environment must be development, staging or production.")
    suffix, raw = await _read_upload(file)
    try:
        report = _normalise(raw, suffix, file.filename or "report")
    except (ValueError, TypeError) as exc:
        raise HTTPException(422, f"Could not parse report: {exc}") from exc
    metadata = dict(report.metadata)
    metadata.update({"data_class": data_class, "environment": environment, "data_origin": "manual_upload"})
    report = report.model_copy(update={"metadata": metadata})
    execution, created = persist_report(db, report, raw)
    return {"status": "ingested" if created else "duplicate", "execution_id": execution.id, "data_class": data_class,
            "project": execution.project.slug, "framework": execution.framework,
            "summary": {"total": execution.total, "passed": execution.passed,
                        "failed": execution.failed, "skipped": execution.skipped}}
