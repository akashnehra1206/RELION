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
