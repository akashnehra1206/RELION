import os
from pathlib import Path

from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile
from fastapi.responses import FileResponse
from sqlalchemy import select
from sqlalchemy.orm import Session

from relion_api.db.models import EvidenceArtifact
from relion_api.db.session import get_db
from relion_api.services.evidence_storage import evidence_path, save_evidence

router = APIRouter(tags=["evidence"])
MAX_UPLOAD_BYTES = 50 * 1024 * 1024


def _item(item: EvidenceArtifact) -> dict:
    return {
        "id": item.id, "execution_id": item.execution_id,
        "test_result_id": item.test_result_id, "filename": item.original_filename,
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
    limit = min(MAX_UPLOAD_BYTES, int(os.getenv("RELION_MAX_EVIDENCE_MB", "50")) * 1024 * 1024)
    content = await file.read(limit + 1)
    if len(content) > limit:
        raise HTTPException(413, "Evidence file exceeds the configured upload limit.")
    media_type = (file.content_type or "application/octet-stream").split(";")[0].lower()
    artifact, created = save_evidence(
        db, execution_id=execution_id, filename=Path(file.filename or "evidence").name,
        media_type=media_type, content=content, test_result_id=test_result_id,
    )
    return {"status": "stored" if created else "duplicate", "evidence": _item(artifact)}


@router.get("/executions/{execution_id}/evidence")
def list_evidence(execution_id: int, db: Session = Depends(get_db)) -> dict:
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
