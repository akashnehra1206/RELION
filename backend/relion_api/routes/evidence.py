import os
from pathlib import Path

from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile
from fastapi.responses import FileResponse
from sqlalchemy import select
from sqlalchemy.orm import Session

from relion_api.db.models import EvidenceArtifact, Execution
from relion_api.db.session import get_db
from relion_api.services.evidence_archive import MAX_ARCHIVE_BYTES, extract_execution_evidence
from relion_api.services.evidence_storage import evidence_path, save_evidence

router = APIRouter(tags=["evidence"])
MAX_UPLOAD_BYTES = 50 * 1024 * 1024


def _max_upload_bytes() -> int:
    try:
        limit_mb = int(os.getenv("RELION_MAX_EVIDENCE_MB", "50"))
    except ValueError as exc:
        raise HTTPException(500, "RELION_MAX_EVIDENCE_MB must be a positive integer.") from exc
    if limit_mb < 1:
        raise HTTPException(500, "RELION_MAX_EVIDENCE_MB must be a positive integer.")
    return min(MAX_UPLOAD_BYTES, limit_mb * 1024 * 1024)


def _item(item: EvidenceArtifact) -> dict:
    return {
        "id": item.id, "execution_id": item.execution_id,
        "test_result_id": item.test_result_id, "filename": item.original_filename,
        "source_path": item.source_path,
        "media_type": item.media_type, "size_bytes": item.size_bytes,
        "content_sha256": item.content_sha256, "created_at": item.created_at.isoformat(),
        "download_url": f"/api/v1/evidence/{item.id}/content",
    }


@router.post("/executions/{execution_id}/evidence")
async def upload_evidence(
    execution_id: int,
    file: UploadFile = File(...),
    test_result_id: int | None = Form(default=None),
    db: Session = Depends(get_db),
) -> dict:
    limit = _max_upload_bytes()
    content = await file.read(limit + 1)
    if len(content) > limit:
        raise HTTPException(413, "Evidence file exceeds the configured upload limit.")
    media_type = (file.content_type or "application/octet-stream").split(";")[0].lower()
    artifact, created = save_evidence(
        db, execution_id=execution_id, filename=Path(file.filename or "evidence").name,
        media_type=media_type, content=content, test_result_id=test_result_id,
    )
    return {"status": "stored" if created else "duplicate", "evidence": _item(artifact)}



@router.post("/executions/{execution_id}/evidence/archive")
async def upload_evidence_archive(
    execution_id: int,
    file: UploadFile = File(...),
    db: Session = Depends(get_db),
) -> dict:
    if db.get(Execution, execution_id) is None:
        raise HTTPException(404, "Execution not found.")
    if Path(file.filename or "").suffix.lower() != ".zip":
        raise HTTPException(415, "Evidence archive must be a ZIP file.")
    content = await file.read(MAX_ARCHIVE_BYTES + 1)
    if len(content) > MAX_ARCHIVE_BYTES:
        raise HTTPException(413, "Evidence archive exceeds the 50 MB upload limit.")
    stored = extract_execution_evidence(db, content, execution_id)
    items = db.scalars(
        select(EvidenceArtifact)
        .where(EvidenceArtifact.execution_id == execution_id)
        .order_by(EvidenceArtifact.created_at, EvidenceArtifact.id)
    ).all()
    return {"status": "ingested", "execution_id": execution_id,
            "evidence_stored": stored, "evidence_total": len(items),
            "items": [_item(item) for item in items]}


@router.get("/executions/{execution_id}/evidence")
def list_evidence(execution_id: int, db: Session = Depends(get_db)) -> dict:
    if db.get(Execution, execution_id) is None:
        raise HTTPException(404, "Execution not found.")
    items = db.scalars(
        select(EvidenceArtifact).where(EvidenceArtifact.execution_id == execution_id)
        .order_by(EvidenceArtifact.created_at, EvidenceArtifact.id)
    ).all()
    return {"items": [_item(item) for item in items], "total": len(items)}


@router.get("/evidence/{evidence_id}/content")
def download_evidence(evidence_id: int, db: Session = Depends(get_db)):
    item = db.get(EvidenceArtifact, evidence_id)
    if item is None:
        raise HTTPException(404, "Evidence not found.")
    return FileResponse(
        evidence_path(item), media_type=item.media_type,
        filename=item.original_filename, content_disposition_type="attachment",
    )
