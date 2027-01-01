import io
import re
import zipfile
import zlib
from pathlib import PurePosixPath

from fastapi import HTTPException
from sqlalchemy import select

from relion_api.db.models import TestResultRecord
from relion_api.services.evidence_storage import MAX_EVIDENCE_BYTES, save_evidence

MAX_ARCHIVE_BYTES = 50 * 1024 * 1024
MAX_EXPANDED_BYTES = 100 * 1024 * 1024

EVIDENCE_MEDIA_TYPES = {
    ".png": "image/png",
    ".jpg": "image/jpeg",
    ".jpeg": "image/jpeg",
    ".webp": "image/webp",
    ".mp4": "video/mp4",
    ".webm": "video/webm",
    ".zip": "application/zip",
    ".json": "application/json",
    ".txt": "text/plain",
    ".log": "text/plain",
    ".trace": "text/plain",
}
MAX_EVIDENCE_FILES = 200
MAX_ARCHIVE_MEMBERS = 1000


def _normalised_name(value: str) -> str:
    return re.sub(r"[^a-z0-9]+", "", value.lower())


def extract_execution_evidence(db, archive_bytes: bytes, execution_id: int) -> int:
    """Persist supported evidence files from a GitHub artifact ZIP."""
    if len(archive_bytes) > MAX_ARCHIVE_BYTES:
        raise HTTPException(413, "Evidence archive exceeds the 50 MB upload limit.")
    try:
        archive = zipfile.ZipFile(io.BytesIO(archive_bytes))
    except zipfile.BadZipFile as exc:
        raise HTTPException(422, "GitHub artifact is not a valid ZIP archive.") from exc

    tests = db.scalars(
        select(TestResultRecord).where(TestResultRecord.execution_id == execution_id)
    ).all()
    evidence_items = []
    expanded_size = 0
    with archive:
        members = archive.infolist()
        if len(members) > MAX_ARCHIVE_MEMBERS:
            raise HTTPException(413, "Evidence archive contains more than 1000 entries.")
        for info in members:
            if info.is_dir():
                continue
            member = PurePosixPath(info.filename)
            if (
                member.is_absolute()
                or ".." in member.parts
                or "\\" in info.filename
                or (member.parts and ":" in member.parts[0])
                or "\x00" in info.filename
            ):
                raise HTTPException(422, "Artifact contains an unsafe file path.")
            if info.flag_bits & 0x1:
                raise HTTPException(422, "Encrypted evidence archives are not supported.")
            expanded_size += info.file_size
            if expanded_size > MAX_EXPANDED_BYTES:
                raise HTTPException(413, "Expanded GitHub artifact exceeds the 100 MB limit.")
            media_type = EVIDENCE_MEDIA_TYPES.get(member.suffix.lower())
            if media_type is None or member.suffix.lower() in {".json", ".xml"}:
                continue
            if info.file_size > MAX_EVIDENCE_BYTES:
                raise HTTPException(413, f"Evidence file '{member.name}' exceeds the 50 MB limit.")
            evidence_items.append((info, media_type))
            if len(evidence_items) > MAX_EVIDENCE_FILES:
                raise HTTPException(413, "GitHub artifact contains more than 200 evidence files.")

        # Read and validate every selected member before persisting any file. A CRC
        # failure late in the archive must not leave a partially ingested execution.
        payloads = []
        actual_expanded_size = 0
        for info, media_type in evidence_items:
            try:
                raw = archive.read(info)
            except (EOFError, RuntimeError, zipfile.BadZipFile, OSError, zlib.error) as exc:
                raise HTTPException(422, "Evidence archive contains a corrupt file.") from exc
            actual_expanded_size += len(raw)
            if actual_expanded_size > MAX_EXPANDED_BYTES:
                raise HTTPException(413, "Expanded GitHub artifact exceeds the 100 MB limit.")
            if raw:
                payloads.append((info, media_type, raw))

    stored = 0
    for info, media_type, raw in payloads:
        path_text = _normalised_name(str(PurePosixPath(info.filename).with_suffix("")))
        matching_test = next(
            (
                test for test in tests
                if _normalised_name(test.name) and _normalised_name(test.name) in path_text
            ),
            None,
        )
        _, created = save_evidence(
            db,
            execution_id=execution_id,
            test_result_id=matching_test.id if matching_test else None,
            filename=PurePosixPath(info.filename).name,
            media_type=media_type,
            content=raw,
        )
        stored += int(created)
    return stored

