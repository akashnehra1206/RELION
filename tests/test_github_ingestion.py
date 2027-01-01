import base64
import io
import json
import zipfile

import pytest
from fastapi import HTTPException
from relion_api.contracts.report import SourceType
from relion_api.db.base import Base
from relion_api.db.models import EvidenceArtifact, Execution, IngestionObservation
from relion_api.services import evidence_archive, github_ingestion
from sqlalchemy import create_engine, select
from sqlalchemy.orm import Session


def _report_bytes() -> bytes:
    return json.dumps({
        "schema_version": "1.0",
        "project": "playwright-sample",
        "framework": "playwright",
        "execution_id": "github-run-123",
        "summary": {"total": 1, "passed": 0, "failed": 1, "skipped": 0},
        "tests": [{
            "name": "preserve real failure",
            "status": "failed",
            "duration_seconds": 1.25,
            "failure_message": "expected title mismatch",
            "failure_detail": "AssertionError: title mismatch",
        }],
    }).encode()


def _zip_report() -> bytes:
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w") as archive:
        archive.writestr("playwright/relion-results.json", _report_bytes())
        archive.writestr("playwright/index.html", "<html>report</html>")
        archive.writestr("playwright/test-results/preserve-real-failure.png", b"png-evidence")
        archive.writestr("playwright/test-results/run.log", "browser console output")
    return buffer.getvalue()


def _db():
    engine = create_engine("sqlite:///:memory:")
    Base.metadata.create_all(engine)
    return Session(engine)


def test_actions_artifact_ingestion_preserves_failure_and_provenance(monkeypatch):
    monkeypatch.setenv("RELION_GITHUB_TOKEN", "test-token")
    monkeypatch.setenv("RELION_GITHUB_ALLOWED_REPOSITORIES", "akashnehra1206/playwright-typescript-automation-framework")
    archive = _zip_report()

    def fake_request(url, expect_json=True):
        if url.endswith("/actions/runs/123"):
            return {
                "html_url": "https://github.com/akashnehra1206/playwright-typescript-automation-framework/actions/runs/123",
                "run_attempt": 2,
                "workflow_id": 99,
                "head_branch": "main",
                "head_sha": "a" * 40,
            }
        if url.endswith("/actions/runs/123/artifacts?per_page=100"):
            return {"artifacts": [{"id": 456, "name": "playwright-relion-report", "expired": False}]}
        if url.endswith("/actions/artifacts/456/zip"):
            return archive
        raise AssertionError(url)

    monkeypatch.setattr(github_ingestion, "_request", fake_request)
    with _db() as db:
        result = github_ingestion.ingest_actions_artifact(
            db,
            repository="akashnehra1206/playwright-typescript-automation-framework",
            run_id=123,
        )
        execution = db.scalar(select(Execution))
        observation = db.scalar(select(IngestionObservation))
        assert result["status"] == "ingested"
        assert execution.failed == 1
        assert execution.tests[0].error_message == "expected title mismatch"
        assert execution.tests[0].stack_trace == "AssertionError: title mismatch"
        assert execution.tests[0].duration_ms == 1250
        assert observation.source_type == SourceType.GITHUB_ACTIONS.value
        assert observation.source_reference.endswith("/artifacts/456")
        assert execution.metadata_json["github"]["run_attempt"] == 2
        assert execution.metadata_json["data_class"] == "real"
        assert execution.metadata_json["environment"] == "development"
        assert execution.metadata_json["data_origin"] == SourceType.GITHUB_ACTIONS.value
        evidence = db.execute(select(EvidenceArtifact)).scalars().all()
        assert result["evidence_stored"] == 2
        assert {item.original_filename for item in evidence} == {"preserve-real-failure.png", "run.log"}
        linked = next(item for item in evidence if item.original_filename.endswith(".png"))
        assert linked.test_result_id == execution.tests[0].id
        assert linked.source_path == "playwright/test-results/preserve-real-failure.png"


def test_repository_report_ingestion_is_pinned_to_commit_and_deduplicates(monkeypatch):
    monkeypatch.setenv("RELION_GITHUB_TOKEN", "test-token")
    monkeypatch.setenv("RELION_GITHUB_ALLOWED_REPOSITORIES", "akashnehra1206/Cypress-Automation")
    raw = _report_bytes()
    sha = "b" * 40

    evidence_raw = b"cypress screenshot bytes"

    def fake_request(url, expect_json=True):
        if url == "https://raw.githubusercontent.com/akashnehra1206/Cypress-Automation/evidence.png":
            return evidence_raw
        assert f"?ref={sha}" in url
        if "cypress/screenshots/preserve-real-failure.png" in url:
            return {
                "type": "file",
                "encoding": "none",
                "download_url": "https://raw.githubusercontent.com/akashnehra1206/Cypress-Automation/evidence.png",
                "sha": "d" * 40,
            }
        return {
            "type": "file",
            "encoding": "base64",
            "content": base64.b64encode(raw).decode(),
            "sha": "c" * 40,
        }

    monkeypatch.setattr(github_ingestion, "_request", fake_request)
    with _db() as db:
        result = github_ingestion.ingest_repository_report(
            db,
            repository="akashnehra1206/Cypress-Automation",
            commit_sha=sha,
            path="mochawesome-report/mochawesome.json",
            project="cypress-sample",
            framework="cypress",
            evidence_paths=["cypress/screenshots/preserve-real-failure.png"],
        )
        execution = db.scalar(select(Execution))
        observation = db.scalar(select(IngestionObservation))
        assert result["status"] == "ingested"
        assert execution.framework == "cypress"
        assert execution.failed == 1
        assert execution.commit_sha == sha
        assert observation.source_type == SourceType.GITHUB_REPOSITORY.value
        assert observation.source_reference.endswith(f"/blob/{sha}/mochawesome-report/mochawesome.json")
        assert execution.metadata_json["data_class"] == "real"
        assert execution.metadata_json["environment"] == "development"
        assert execution.metadata_json["data_origin"] == SourceType.GITHUB_REPOSITORY.value
        assert result["evidence_stored"] == 1
        evidence = db.scalars(select(EvidenceArtifact)).all()
        assert len(evidence) == 1
        assert evidence[0].original_filename == "preserve-real-failure.png"
        assert evidence[0].media_type == "image/png"
        assert evidence[0].test_result_id == execution.tests[0].id
        assert evidence[0].source_path == "cypress/screenshots/preserve-real-failure.png"
        duplicate = github_ingestion.ingest_repository_report(
            db,
            repository="akashnehra1206/Cypress-Automation",
            commit_sha=sha,
            path="mochawesome-report/mochawesome.json",
            project="cypress-sample",
            framework="cypress",
        )
        assert duplicate["status"] == "duplicate"
        assert len(db.scalars(select(Execution)).all()) == 1
        assert len(db.scalars(select(IngestionObservation)).all()) == 1


def test_repository_report_rejects_branch_name_instead_of_commit_sha(monkeypatch):
    monkeypatch.setenv("RELION_GITHUB_TOKEN", "test-token")
    monkeypatch.setenv("RELION_GITHUB_ALLOWED_REPOSITORIES", "akashnehra1206/Cypress-Automation")
    with _db() as db:
        with pytest.raises(HTTPException) as exc_info:
            github_ingestion.ingest_repository_report(
                db,
                repository="akashnehra1206/Cypress-Automation",
                commit_sha="main",
                path="mochawesome-report/mochawesome.json",
            )

        assert exc_info.value.status_code == 422


def test_report_archive_rejects_path_traversal():
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w") as archive:
        archive.writestr("../escape.json", "{}")
    with pytest.raises(HTTPException) as exc_info:
        github_ingestion._report_member(buffer.getvalue())

    assert exc_info.value.status_code == 422



def test_evidence_extraction_rejects_zip_path_traversal():
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w") as archive:
        archive.writestr("../outside.png", b"unsafe")
    with pytest.raises(HTTPException) as exc_info:
        evidence_archive.extract_execution_evidence(_db(), buffer.getvalue(), 1)

    assert exc_info.value.status_code == 422


def test_repository_report_rejects_unsafe_evidence_path_before_persisting(monkeypatch):
    monkeypatch.setenv("RELION_GITHUB_TOKEN", "test-token")
    monkeypatch.setenv("RELION_GITHUB_ALLOWED_REPOSITORIES", "akashnehra1206/Cypress-Automation")
    raw = _report_bytes()
    sha = "e" * 40

    def fake_request(url, expect_json=True):
        assert f"?ref={sha}" in url
        return {
            "type": "file",
            "encoding": "base64",
            "content": base64.b64encode(raw).decode(),
            "sha": "f" * 40,
        }

    monkeypatch.setattr(github_ingestion, "_request", fake_request)
    with _db() as db:
        with pytest.raises(HTTPException) as exc_info:
            github_ingestion.ingest_repository_report(
                db,
                repository="akashnehra1206/Cypress-Automation",
                commit_sha=sha,
                path="mochawesome-report/mochawesome.json",
                evidence_paths=["../outside.png"],
            )
        assert exc_info.value.status_code == 422
        assert db.scalars(select(Execution)).all() == []
