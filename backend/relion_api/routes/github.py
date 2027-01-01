import hmac
import os

from fastapi import APIRouter, Depends, Header, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from relion_api.db.models import RepositoryIntegration
from relion_api.db.session import get_db
from relion_api.services.discovery import register_repository, scan_repositories
from relion_api.services.github_ingestion import ingest_actions_artifact, ingest_repository_report

router = APIRouter(prefix="/github", tags=["github-ingestion"])


def _authorize_github_ingestion(supplied_key: str | None) -> None:
    expected_key = os.getenv("RELION_GITHUB_INGESTION_KEY")
    if not expected_key:
        raise HTTPException(503, "GitHub ingestion is disabled until RELION_GITHUB_INGESTION_KEY is configured.")
    if not supplied_key or not hmac.compare_digest(supplied_key, expected_key):
        raise HTTPException(401, "Invalid GitHub ingestion key.")


class ActionsArtifactRequest(BaseModel):
    repository: str = Field(min_length=3, max_length=100)
    run_id: int = Field(gt=0)
    artifact_name: str | None = None
    project: str | None = None
    framework: str | None = None


class RepositoryReportRequest(BaseModel):
    repository: str = Field(min_length=3, max_length=200)
    commit_sha: str = Field(min_length=40, max_length=40)
    path: str = Field(min_length=1, max_length=300)
    project: str | None = None
    framework: str | None = None
    evidence_paths: list[str] = Field(default_factory=list, max_length=200)


class RepositoryRegistrationRequest(BaseModel):
    repository: str = Field(min_length=3, max_length=200)
    project: str = Field(min_length=1, max_length=120)
    framework: str = Field(min_length=1, max_length=80)
    source_type: str
    branch: str = Field(default="main", min_length=1, max_length=255)
    report_path: str | None = Field(default=None, max_length=500)
    artifact_name: str | None = Field(default=None, max_length=200)
    evidence_patterns: list[str] = Field(default_factory=list, max_length=50)


class IntegrationStatusRequest(BaseModel):
    enabled: bool


@router.post("/actions/ingest")
def ingest_github_actions_artifact(request: ActionsArtifactRequest, db: Session = Depends(get_db),
    ingestion_key: str | None = Header(default=None, alias="X-RELION-GITHUB-INGESTION-KEY")) -> dict:
    _authorize_github_ingestion(ingestion_key)
    return ingest_actions_artifact(db, repository=request.repository, run_id=request.run_id,
        artifact_name=request.artifact_name, project=request.project, framework=request.framework)


@router.post("/repository/ingest")
def ingest_github_repository_report(request: RepositoryReportRequest, db: Session = Depends(get_db),
    ingestion_key: str | None = Header(default=None, alias="X-RELION-GITHUB-INGESTION-KEY")) -> dict:
    _authorize_github_ingestion(ingestion_key)
    return ingest_repository_report(db, repository=request.repository, commit_sha=request.commit_sha,
        path=request.path, project=request.project, framework=request.framework,
        evidence_paths=request.evidence_paths)


@router.post("/discovery/repositories", status_code=201)
def add_discovery_repository(request: RepositoryRegistrationRequest, db: Session = Depends(get_db),
    ingestion_key: str | None = Header(default=None, alias="X-RELION-GITHUB-INGESTION-KEY")) -> dict:
    _authorize_github_ingestion(ingestion_key)
    item = register_repository(db, repository=request.repository, project=request.project,
        framework=request.framework, source_type=request.source_type, branch=request.branch,
        report_path=request.report_path, artifact_name=request.artifact_name,
        evidence_patterns=request.evidence_patterns)
    return {"id": item.id, "repository": item.repository, "project": item.project_slug,
        "framework": item.framework, "source_type": item.source_type, "branch": item.branch,
        "enabled": item.enabled, "evidence_patterns": item.evidence_patterns or []}


@router.get("/discovery/repositories")
def list_discovery_repositories(db: Session = Depends(get_db),
    ingestion_key: str | None = Header(default=None, alias="X-RELION-GITHUB-INGESTION-KEY")) -> dict:
    _authorize_github_ingestion(ingestion_key)
    items = db.scalars(select(RepositoryIntegration).order_by(RepositoryIntegration.id)).all()
    return {"items": [{"id": x.id, "repository": x.repository, "project": x.project_slug,
        "framework": x.framework, "source_type": x.source_type, "branch": x.branch,
        "enabled": x.enabled, "last_run_id": x.last_run_id, "last_commit_sha": x.last_commit_sha,
        "last_checked_at": x.last_checked_at.isoformat() if x.last_checked_at else None,
        "evidence_patterns": x.evidence_patterns or []} for x in items]}


@router.patch("/discovery/repositories/{integration_id}")
def set_discovery_repository_status(integration_id: int, request: IntegrationStatusRequest,
    db: Session = Depends(get_db),
    ingestion_key: str | None = Header(default=None, alias="X-RELION-GITHUB-INGESTION-KEY")) -> dict:
    _authorize_github_ingestion(ingestion_key)
    item = db.get(RepositoryIntegration, integration_id)
    if item is None:
        raise HTTPException(404, "Repository integration not found.")
    item.enabled = request.enabled
    db.commit()
    return {"id": item.id, "enabled": item.enabled}


@router.post("/discovery/scan")
def run_discovery_scan(db: Session = Depends(get_db),
    ingestion_key: str | None = Header(default=None, alias="X-RELION-GITHUB-INGESTION-KEY")) -> dict:
    _authorize_github_ingestion(ingestion_key)
    return scan_repositories(db)
