import base64
import io
import json
import os
import re
from typing import Any
from urllib.parse import quote
from pathlib import PurePosixPath

import requests
import zipfile
from fastapi import HTTPException

from relion_api.contracts.report import ReportEnvelope, SourceType
from relion_api.services.evidence_archive import EVIDENCE_MEDIA_TYPES, extract_execution_evidence
from relion_api.services.evidence_storage import MAX_EVIDENCE_BYTES, save_evidence
from relion_api.services.normalizer import normalize_json_report, normalize_junit_xml
from relion_api.services.persistence import persist_report

API_ROOT = "https://api.github.com"
MAX_REPORT_BYTES = 25 * 1024 * 1024
MAX_ARCHIVE_BYTES = 50 * 1024 * 1024
MAX_EXPANDED_BYTES = 100 * 1024 * 1024
TIMEOUT_SECONDS = 30


def _github_config() -> tuple[str, set[str]]:
    token = os.getenv("RELION_GITHUB_TOKEN") or os.getenv("GITHUB_TOKEN")
    allowed = {
        value.strip().lower()
        for value in os.getenv("RELION_GITHUB_ALLOWED_REPOSITORIES", "").split(",")
        if value.strip()
    }
    if not token:
        raise HTTPException(503, "GitHub integration is not configured: RELION_GITHUB_TOKEN is missing.")
    if not allowed:
        raise HTTPException(503, "Configure RELION_GITHUB_ALLOWED_REPOSITORIES before using GitHub ingestion.")
    return token, allowed


def _validate_repository(repository: str) -> tuple[str, str]:
    token, allowed = _github_config()
    del token
    if repository.lower() not in allowed:
        raise HTTPException(403, f"Repository '{repository}' is not in RELION_GITHUB_ALLOWED_REPOSITORIES.")
    parts = repository.split("/")
    if len(parts) != 2 or not all(re.fullmatch(r"[A-Za-z0-9_.-]+", part) for part in parts):
        raise HTTPException(422, "Repository must use the owner/name format.")
    return parts[0], parts[1]


def _request(url: str, *, expect_json: bool = True) -> Any:
    token, _ = _github_config()
    try:
        response = requests.get(
            url,
            headers={
                "Accept": "application/vnd.github+json",
                "Authorization": f"Bearer {token}",
                "X-GitHub-Api-Version": "2022-11-28",
            },
            timeout=TIMEOUT_SECONDS,
        )
        response.raise_for_status()
    except requests.RequestException as exc:
        status = getattr(getattr(exc, "response", None), "status_code", None)
        if status == 404:
            raise HTTPException(404, "GitHub resource was not found or is not accessible.") from exc
        if status == 401 or status == 403:
            raise HTTPException(502, "GitHub rejected RELION's credentials or repository permissions.") from exc
        raise HTTPException(502, f"GitHub request failed: {exc}") from exc
    return response.json() if expect_json else response.content


def _normalise_report(raw: bytes, filename: str) -> ReportEnvelope:
    if len(raw) > MAX_REPORT_BYTES:
        raise HTTPException(413, f"Report '{filename}' exceeds the 25 MB limit.")
    suffix = PurePosixPath(filename).suffix.lower()
    try:
        if suffix == ".json":
            return normalize_json_report(json.loads(raw), filename=filename)
        if suffix == ".xml":
            return normalize_junit_xml(raw, filename=filename)
    except (ValueError, TypeError, UnicodeDecodeError) as exc:
        raise HTTPException(422, f"Could not parse GitHub report '{filename}': {exc}") from exc
    raise HTTPException(415, f"Unsupported report format for '{filename}'. Use JSON or JUnit XML.")


def _report_member(archive_bytes: bytes) -> tuple[str, bytes]:
    if len(archive_bytes) > MAX_ARCHIVE_BYTES:
        raise HTTPException(413, "GitHub report artifact exceeds the 50 MB download limit.")
    try:
        with zipfile.ZipFile(io.BytesIO(archive_bytes)) as archive:
            candidates = []
            expanded_size = 0
            for info in archive.infolist():
                if info.is_dir():
                    continue
                member = PurePosixPath(info.filename)
                if member.is_absolute() or ".." in member.parts:
                    raise HTTPException(422, "Artifact contains an unsafe file path.")
                expanded_size += info.file_size
                if expanded_size > MAX_EXPANDED_BYTES:
                    raise HTTPException(413, "Expanded GitHub artifact exceeds the 100 MB limit.")
                if member.suffix.lower() in {".json", ".xml"}:
                    candidates.append(info.filename)
            if not candidates:
                raise HTTPException(404, "The selected artifact contains no JSON or JUnit XML report.")
            candidates.sort(key=lambda name: (
                0 if "relion" in PurePosixPath(name).name.lower() else 1,
                0 if PurePosixPath(name).suffix.lower() == ".json" else 1,
                name,
            ))
            filename = candidates[0]
            info = archive.getinfo(filename)
            if info.file_size > MAX_REPORT_BYTES:
                raise HTTPException(413, f"Report '{filename}' exceeds the 25 MB limit.")
            return filename, archive.read(filename)
    except zipfile.BadZipFile as exc:
        raise HTTPException(422, "GitHub artifact is not a valid ZIP archive.") from exc




def ingest_actions_artifact(
    db,
    repository: str,
    run_id: int,
    artifact_name: str | None = None,
    project: str | None = None,
    framework: str | None = None,
) -> dict:
    owner, name = _validate_repository(repository)
    if run_id <= 0:
        raise HTTPException(422, "run_id must be a positive integer.")
    base = f"{API_ROOT}/repos/{owner}/{name}"
    run = _request(f"{base}/actions/runs/{run_id}")
    artifacts = _request(f"{base}/actions/runs/{run_id}/artifacts?per_page=100").get("artifacts", [])
    available = [item for item in artifacts if not item.get("expired")]
    if artifact_name:
        available = [item for item in available if item.get("name") == artifact_name]
    else:
        preferred = [item for item in available if any(word in item.get("name", "").lower() for word in ("relion", "report"))]
        available = preferred
    if not available:
        raise HTTPException(404, "No eligible report artifact was found for this workflow run.")
    if len(available) > 1:
        names = ", ".join(item.get("name", "unnamed") for item in available)
        raise HTTPException(409, f"Multiple report artifacts found ({names}); provide artifact_name.")
    artifact = available[0]
    archive = _request(
        f"{base}/actions/artifacts/{artifact['id']}/zip",
        expect_json=False,
    )
    filename, raw = _report_member(archive)
    report = _normalise_report(raw, filename)
    run_url = run.get("html_url") or f"https://github.com/{repository}/actions/runs/{run_id}"
    source_reference = f"{run_url}/artifacts/{artifact['id']}"
    metadata = dict(report.metadata)
    metadata.update({
        "data_class": "real",
        "environment": os.getenv("RELION_ENV", "development"),
        "data_origin": SourceType.GITHUB_ACTIONS.value,
    })
    metadata["github"] = {
        "repository": repository,
        "run_id": run_id,
        "run_attempt": run.get("run_attempt"),
        "workflow_id": run.get("workflow_id"),
        "artifact_id": artifact.get("id"),
        "artifact_name": artifact.get("name"),
        "artifact_created_at": artifact.get("created_at"),
    }
    report = report.model_copy(update={
        "project": project or report.project or name,
        "framework": framework or report.framework,
        "source_type": SourceType.GITHUB_ACTIONS,
        "source_reference": source_reference,
        "run_url": run_url,
        "branch": run.get("head_branch") or report.branch,
        "commit": run.get("head_sha") or report.commit,
        "metadata": metadata,
    })
    execution, created = persist_report(db, report, raw)
    evidence_count = extract_execution_evidence(db, archive, execution.id)
    return {
        "status": "ingested" if created else "duplicate",
        "execution_id": execution.id,
        "repository": repository,
        "run_id": run_id,
        "artifact_name": artifact.get("name"),
        "report_filename": filename,
        "evidence_stored": evidence_count,
        "framework": execution.framework,
        "summary": {"total": execution.total, "passed": execution.passed, "failed": execution.failed, "skipped": execution.skipped},
    }


def ingest_repository_report(
    db,
    repository: str,
    commit_sha: str,
    path: str,
    project: str | None = None,
    framework: str | None = None,
    evidence_paths: list[str] | None = None,
) -> dict:
    owner, name = _validate_repository(repository)
    if not re.fullmatch(r"[0-9a-fA-F]{40}", commit_sha):
        raise HTTPException(422, "commit_sha must be a full 40-character Git commit SHA.")
    parts = PurePosixPath(path)
    if parts.is_absolute() or not parts.parts or ".." in parts.parts:
        raise HTTPException(422, "Report path must be a safe repository-relative path.")
    if parts.suffix.lower() not in {".json", ".xml"}:
        raise HTTPException(415, "Repository report must be JSON or JUnit XML.")
    encoded_path = quote(str(parts), safe="/")
    url = f"{API_ROOT}/repos/{owner}/{name}/contents/{encoded_path}?ref={commit_sha}"
    content = _request(url)
    if content.get("type") != "file":
        raise HTTPException(422, "The selected GitHub path is not a file.")
    if content.get("encoding") != "base64" or not content.get("content"):
        raise HTTPException(422, "GitHub did not return base64 file content.")
    try:
        raw = base64.b64decode(content["content"], validate=False)
    except (ValueError, TypeError) as exc:
        raise HTTPException(422, "GitHub returned invalid base64 report content.") from exc
    report = _normalise_report(raw, str(parts))
    source_reference = f"https://github.com/{repository}/blob/{commit_sha}/{encoded_path}"
    metadata = dict(report.metadata)
    metadata.update({
        "data_class": "real",
        "environment": os.getenv("RELION_ENV", "development"),
        "data_origin": SourceType.GITHUB_REPOSITORY.value,
    })
    metadata["github"] = {
        "repository": repository,
        "commit_sha": commit_sha,
        "path": str(parts),
        "blob_sha": content.get("sha"),
    }
    report = report.model_copy(update={
        "project": project or report.project or name,
        "framework": framework or report.framework,
        "source_type": SourceType.GITHUB_REPOSITORY,
        "source_reference": source_reference,
        "commit": commit_sha,
        "metadata": metadata,
    })
    requested_paths = evidence_paths or []
    if len(requested_paths) > 200:
        raise HTTPException(413, "At most 200 repository evidence paths may be supplied.")
    evidence_payloads = []
    for evidence_path in requested_paths:
        evidence_parts = PurePosixPath(evidence_path)
        if (
            evidence_parts.is_absolute()
            or not evidence_parts.parts
            or ".." in evidence_parts.parts
            or "\\" in evidence_path
            or (evidence_parts.parts and ":" in evidence_parts.parts[0])
        ):
            raise HTTPException(422, "Evidence path must be a safe repository-relative path.")
        media_type = EVIDENCE_MEDIA_TYPES.get(evidence_parts.suffix.lower())
        if media_type is None:
            raise HTTPException(415, f"Unsupported repository evidence format: '{evidence_parts.suffix}'.")
        evidence_url = (
            f"{API_ROOT}/repos/{owner}/{name}/contents/"
            f"{quote(str(evidence_parts), safe='/')}?ref={commit_sha}"
        )
        evidence_content = _request(evidence_url)
        if evidence_content.get("type") != "file":
            raise HTTPException(422, f"GitHub did not return a file for '{evidence_path}'.")
        if evidence_content.get("encoding") == "base64":
            try:
                evidence_raw = base64.b64decode(evidence_content.get("content", ""), validate=True)
            except (ValueError, TypeError) as exc:
                raise HTTPException(422, f"GitHub returned invalid evidence content for '{evidence_path}'.") from exc
        elif evidence_content.get("encoding") == "none" and evidence_content.get("download_url"):
            evidence_raw = _request(evidence_content["download_url"], expect_json=False)
        else:
            raise HTTPException(422, f"GitHub did not provide downloadable evidence content for '{evidence_path}'.")
        if len(evidence_raw) > MAX_EVIDENCE_BYTES:
            raise HTTPException(413, f"Repository evidence '{evidence_path}' exceeds the 50 MB limit.")
        if evidence_raw:
            evidence_payloads.append((str(evidence_parts), evidence_parts.name, media_type, evidence_raw))

    execution, created = persist_report(db, report, raw)
    evidence_stored = 0
    for evidence_path, evidence_filename, media_type, evidence_raw in evidence_payloads:
        normalised_path = re.sub(r"[^a-z0-9]+", "", str(PurePosixPath(evidence_path).with_suffix("")).lower())
        matching_test = next(
            (
                test for test in execution.tests
                if re.sub(r"[^a-z0-9]+", "", test.name.lower())
                and re.sub(r"[^a-z0-9]+", "", test.name.lower()) in normalised_path
            ),
            None,
        )
        _, evidence_created = save_evidence(
            db,
            execution_id=execution.id,
            test_result_id=matching_test.id if matching_test else None,
            filename=evidence_filename,
            media_type=media_type,
            content=evidence_raw,
        )
        evidence_stored += int(evidence_created)
    return {
        "status": "ingested" if created else "duplicate",
        "execution_id": execution.id,
        "repository": repository,
        "commit_sha": commit_sha,
        "blob_sha": content.get("sha"),
        "report_filename": str(parts),
        "evidence_stored": evidence_stored,
        "framework": execution.framework,
        "summary": {"total": execution.total, "passed": execution.passed, "failed": execution.failed, "skipped": execution.skipped},
    }
