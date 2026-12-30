import json
from pathlib import Path
from fastapi import APIRouter, File, HTTPException, UploadFile
from relion_api.services.normalizer import normalize_json_report, normalize_junit_xml

router = APIRouter(tags=["ingestion"])
ALLOWED_SUFFIXES = {".json", ".xml"}
MAX_BYTES = 25 * 1024 * 1024

@router.post("/ingestions/preview")
async def preview_report(file: UploadFile = File(...)) -> dict:
    suffix = Path(file.filename or "").suffix.lower()
    if suffix not in ALLOWED_SUFFIXES:
        raise HTTPException(415, "Supported report formats: JSON and JUnit XML.")
    raw = await file.read(MAX_BYTES + 1)
    if len(raw) > MAX_BYTES:
        raise HTTPException(413, "Report exceeds the 25 MB development limit.")
    try:
        if suffix == ".json":
            report = normalize_json_report(json.loads(raw), filename=file.filename or "report.json")
        else:
            report = normalize_junit_xml(raw, filename=file.filename or "report.xml")
    except (ValueError, TypeError) as exc:
        raise HTTPException(422, f"Could not parse report: {exc}") from exc
    return {"status": "preview", "source_type": "manual_upload", "original_filename": file.filename, "report": report.model_dump(mode="json"), "note": "Preview only. Database persistence is not implemented in this scaffold."}
