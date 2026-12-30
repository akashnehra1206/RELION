import json
from pathlib import Path

from fastapi import APIRouter, Depends, File, HTTPException, UploadFile
from sqlalchemy.orm import Session

from relion_api.db.session import get_db
from relion_api.services.normalizer import normalize_json_report, normalize_junit_xml
from relion_api.services.persistence import persist_report

router = APIRouter(tags=["ingestion"])
ALLOWED_SUFFIXES = {".json", ".xml"}
MAX_BYTES = 25 * 1024 * 1024

def _normalise(raw: bytes, suffix: str, filename: str):
    if suffix == ".json":
        return normalize_json_report(json.loads(raw), filename=filename)
    return normalize_junit_xml(raw, filename=filename)

async def _read_upload(file: UploadFile) -> tuple[str, bytes]:
    suffix = Path(file.filename or "").suffix.lower()
    if suffix not in ALLOWED_SUFFIXES:
        raise HTTPException(415, "Supported report formats: JSON and JUnit XML.")
    raw = await file.read(MAX_BYTES + 1)
    if len(raw) > MAX_BYTES:
        raise HTTPException(413, "Report exceeds the 25 MB development limit.")
    return suffix, raw

@router.post("/ingestions/preview")
async def preview_report(file: UploadFile = File(...)) -> dict:
    suffix, raw = await _read_upload(file)
    try:
        report = _normalise(raw, suffix, file.filename or "report")
    except (ValueError, TypeError) as exc:
        raise HTTPException(422, f"Could not parse report: {exc}") from exc
    return {"status": "preview", "source_type": "manual_upload", "original_filename": file.filename, "report": report.model_dump(mode="json")}

@router.post("/ingestions")
async def ingest_report(file: UploadFile = File(...), db: Session = Depends(get_db)) -> dict:
    suffix, raw = await _read_upload(file)
    try:
        report = _normalise(raw, suffix, file.filename or "report")
    except (ValueError, TypeError) as exc:
        raise HTTPException(422, f"Could not parse report: {exc}") from exc
    execution, created = persist_report(db, report, raw)
    return {"status": "ingested" if created else "duplicate", "execution_id": execution.id,
        "project": execution.project.slug, "framework": execution.framework,
        "summary": {"total": execution.total, "passed": execution.passed, "failed": execution.failed, "skipped": execution.skipped}}
