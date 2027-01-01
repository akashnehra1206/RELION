import hashlib
import os
import uuid
from pathlib import Path

from fastapi import HTTPException
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from relion_api.db.models import EvidenceArtifact, Execution, TestResultRecord

ALLOWED_MEDIA_TYPES = {
    "image/png", "image/jpeg", "image/webp",
    "video/mp4", "video/webm",
    "application/zip", "application/json", "text/plain",
}
MAX_EVIDENCE_BYTES = 50 * 1024 * 1024


def storage_root() -> Path:
    return Path(os.getenv("RELION_EVIDENCE_STORAGE_PATH", "./data/evidence")).resolve()


def save_evidence(
    db: Session, *, execution_id: int, filename: str, media_type: str,
    content: bytes, test_result_id: int | None = None, source_path: str | None = None,
) -> tuple[EvidenceArtifact, bool]:
    if media_type not in ALLOWED_MEDIA_TYPES:
        raise HTTPException(415, "Unsupported evidence media type.")
    if not content:
        raise HTTPException(422, "Evidence file is empty.")
    if len(content) > MAX_EVIDENCE_BYTES:
        raise HTTPException(413, "Evidence file exceeds the 50 MB limit.")
    execution = db.get(Execution, execution_id)
    if execution is None:
        raise HTTPException(404, "Execution not found.")
    if test_result_id is not None:
        test = db.get(TestResultRecord, test_result_id)
        if test is None or test.execution_id != execution_id:
            raise HTTPException(422, "test_result_id does not belong to this execution.")

    digest = hashlib.sha256(content).hexdigest()
    existing = db.scalar(select(EvidenceArtifact).where(
        EvidenceArtifact.execution_id == execution_id,
        EvidenceArtifact.content_sha256 == digest,
    ))
    if existing is not None:
        return existing, False

    safe_name = Path(filename or "evidence").name.replace("\\", "_")
    safe_name = "".join(char for char in safe_name if char.isalnum() or char in "._-")[:180] or "evidence"
    key = f"{execution_id}/{uuid.uuid4().hex}_{safe_name}"
    root = storage_root()
    destination = (root / key).resolve()
    if root not in destination.parents:
        raise HTTPException(422, "Invalid evidence storage path.")
    destination.parent.mkdir(parents=True, exist_ok=True)
    destination.write_bytes(content)
    artifact = EvidenceArtifact(
        execution_id=execution_id, test_result_id=test_result_id,
        original_filename=safe_name, source_path=source_path,
        media_type=media_type,
        storage_key=key, size_bytes=len(content), content_sha256=digest,
    )
    db.add(artifact)
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        destination.unlink(missing_ok=True)
        existing = db.scalar(select(EvidenceArtifact).where(
            EvidenceArtifact.execution_id == execution_id,
            EvidenceArtifact.content_sha256 == digest,
        ))
        if existing is None:
            raise
        return existing, False
    except Exception:
        db.rollback()
        destination.unlink(missing_ok=True)
        raise
    db.refresh(artifact)
    return artifact, True


def evidence_path(artifact: EvidenceArtifact) -> Path:
    root = storage_root()
    path = (root / artifact.storage_key).resolve()
    if root not in path.parents or not path.is_file():
        raise HTTPException(404, "Evidence file is unavailable.")
    return path
