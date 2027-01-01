from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.pool import StaticPool
from sqlalchemy.orm import Session

from relion_api.db.base import Base
from relion_api.db.models import EvidenceArtifact, Execution, Project, TestResultRecord
from relion_api.db.session import get_db
from relion_api.routes.evidence import router


def _client(tmp_path, monkeypatch):
    monkeypatch.setenv("RELION_EVIDENCE_STORAGE_PATH", str(tmp_path / "evidence"))
    engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.create_all(engine)
    db = Session(engine)
    project = Project(slug="evidence-project", display_name="Evidence project")
    db.add(project)
    db.flush()
    execution = Execution(
        project_id=project.id, fingerprint="a" * 64, external_execution_id="evidence-run",
        framework="playwright", schema_version="1.0", status="failed",
        total=1, passed=0, failed=1, skipped=0, unknown=0,
        generated_at=__import__("datetime").datetime.now(__import__("datetime").UTC),
        metadata_json={},
    )
    db.add(execution)
    db.flush()
    test = TestResultRecord(
        execution_id=execution.id, name="failed test", status="failed",
        error_message="assertion failed",
    )
    db.add(test)
    db.commit()
    app = FastAPI()
    app.include_router(router, prefix="/api/v1")
    app.dependency_overrides[get_db] = lambda: db
    return TestClient(app), db, execution, test


def test_evidence_upload_download_and_deduplication(tmp_path, monkeypatch):
    client, db, execution, test = _client(tmp_path, monkeypatch)
    payload = b"fake-png-evidence"
    first = client.post(
        f"/api/v1/executions/{execution.id}/evidence",
        files={"file": ("failure.png", payload, "image/png")},
        data={"test_result_id": str(test.id)},
    )
    assert first.status_code == 200
    assert first.json()["status"] == "stored"
    evidence_id = first.json()["evidence"]["id"]

    duplicate = client.post(
        f"/api/v1/executions/{execution.id}/evidence",
        files={"file": ("renamed.png", payload, "image/png")},
    )
    assert duplicate.status_code == 200
    assert duplicate.json()["status"] == "duplicate"
    assert duplicate.json()["evidence"]["id"] == evidence_id

    listing = client.get(f"/api/v1/executions/{execution.id}/evidence")
    assert listing.status_code == 200
    assert listing.json()["total"] == 1
    downloaded = client.get(f"/api/v1/evidence/{evidence_id}/content")
    assert downloaded.status_code == 200
    assert downloaded.content == payload
    assert downloaded.headers["content-type"].startswith("image/png")
    assert db.query(EvidenceArtifact).count() == 1


def test_evidence_rejects_wrong_execution_test_and_unsupported_media(tmp_path, monkeypatch):
    client, _, execution, _ = _client(tmp_path, monkeypatch)
    wrong_test = client.post(
        f"/api/v1/executions/{execution.id}/evidence",
        files={"file": ("trace.zip", b"zip", "application/zip")},
        data={"test_result_id": "99999"},
    )
    assert wrong_test.status_code == 422
    unsupported = client.post(
        f"/api/v1/executions/{execution.id}/evidence",
        files={"file": ("payload.exe", b"bad", "application/octet-stream")},
    )
    assert unsupported.status_code == 415


def test_evidence_requires_existing_execution(tmp_path, monkeypatch):
    client, _, _, _ = _client(tmp_path, monkeypatch)
    response = client.post(
        "/api/v1/executions/99999/evidence",
        files={"file": ("trace.zip", b"zip", "application/zip")},
    )
    assert response.status_code == 404



def _archive(files):
    import io
    import zipfile

    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w") as archive:
        for name, content in files:
            archive.writestr(name, content)
    return buffer.getvalue()


def test_manual_evidence_archive_upload_extracts_and_links_files(tmp_path, monkeypatch):
    client, db, execution, test = _client(tmp_path, monkeypatch)
    payload = _archive([
        ("playwright/test-results/failed-test/screenshot.png", b"png-data"),
        ("playwright/test-results/failed-test/trace.zip", b"trace-data"),
        ("playwright/test-results/failed-test/report.json", b'{"ignored": true}'),
    ])
    response = client.post(
        f"/api/v1/executions/{execution.id}/evidence/archive",
        files={"file": ("evidence.zip", payload, "application/zip")},
    )
    assert response.status_code == 200
    result = response.json()
    assert result["evidence_stored"] == 2
    assert result["evidence_total"] == 2
    assert {item["filename"] for item in result["items"]} == {"screenshot.png", "trace.zip"}
    screenshot = next(item for item in result["items"] if item["filename"] == "screenshot.png")
    assert screenshot["test_result_id"] == test.id
    assert screenshot["source_path"] == "playwright/test-results/failed-test/screenshot.png"
    assert db.query(EvidenceArtifact).count() == 2


def test_manual_evidence_archive_rejects_unsafe_paths(tmp_path, monkeypatch):
    client, _, execution, _ = _client(tmp_path, monkeypatch)
    payload = _archive([("../outside.png", b"unsafe")])
    response = client.post(
        f"/api/v1/executions/{execution.id}/evidence/archive",
        files={"file": ("evidence.zip", payload, "application/zip")},
    )
    assert response.status_code == 422


def test_manual_evidence_archive_rejects_invalid_zip_and_wrong_extension(tmp_path, monkeypatch):
    client, _, execution, _ = _client(tmp_path, monkeypatch)
    invalid = client.post(
        f"/api/v1/executions/{execution.id}/evidence/archive",
        files={"file": ("evidence.zip", b"not-a-zip", "application/zip")},
    )
    assert invalid.status_code == 422
    wrong_extension = client.post(
        f"/api/v1/executions/{execution.id}/evidence/archive",
        files={"file": ("evidence.tar", b"archive", "application/octet-stream")},
    )
    assert wrong_extension.status_code == 415


def test_evidence_listing_returns_404_for_missing_execution(tmp_path, monkeypatch):
    client, _, _, _ = _client(tmp_path, monkeypatch)
    response = client.get("/api/v1/executions/99999/evidence")
    assert response.status_code == 404


def test_evidence_upload_rejects_invalid_configured_limit(tmp_path, monkeypatch):
    client, _, execution, _ = _client(tmp_path, monkeypatch)
    monkeypatch.setenv("RELION_MAX_EVIDENCE_MB", "invalid")
    response = client.post(
        f"/api/v1/executions/{execution.id}/evidence",
        files={"file": ("trace.txt", b"trace", "text/plain")},
    )
    assert response.status_code == 500



def test_manual_evidence_archive_rejects_windows_drive_paths(tmp_path, monkeypatch):
    client, _, execution, _ = _client(tmp_path, monkeypatch)
    payload = _archive([("C:/outside.png", b"unsafe")])
    response = client.post(
        f"/api/v1/executions/{execution.id}/evidence/archive",
        files={"file": ("evidence.zip", payload, "application/zip")},
    )
    assert response.status_code == 422


def test_manual_evidence_archive_rejects_too_many_entries(tmp_path, monkeypatch):
    client, _, execution, _ = _client(tmp_path, monkeypatch)
    payload = _archive([(f"evidence/{index}.png", b"x") for index in range(1001)])
    response = client.post(
        f"/api/v1/executions/{execution.id}/evidence/archive",
        files={"file": ("evidence.zip", payload, "application/zip")},
    )
    assert response.status_code == 413


def test_manual_evidence_archive_validates_all_members_before_persisting(tmp_path, monkeypatch):
    client, db, execution, _ = _client(tmp_path, monkeypatch)
    payload = _archive([
        ("first/screenshot.png", b"valid-image-data"),
        ("second/trace.zip", b"corrupt-archive-data"),
    ])
    payload = payload.replace(b"corrupt-archive-data", b"corrupt-archive-fail")
    response = client.post(
        f"/api/v1/executions/{execution.id}/evidence/archive",
        files={"file": ("evidence.zip", payload, "application/zip")},
    )
    assert response.status_code == 422
    assert response.json()["detail"] == "Evidence archive contains a corrupt file."
    assert db.query(EvidenceArtifact).count() == 0
    assert not list((tmp_path / "evidence").rglob("*")) if (tmp_path / "evidence").exists() else True
