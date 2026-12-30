import hmac
import os

from fastapi import APIRouter, Depends, Header, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from relion_api.db.session import get_db
from relion_api.services.github_ingestion import ingest_actions_artifact, ingest_repository_report

router = APIRouter(prefix="/github", tags=["github-ingestion"])


def _authorize_github_ingestion(supplied_key: str | None) -> None:
    expected_key = os.getenv("RELION_GITHUB_INGESTION_KEY")
    if not expected_key:
        raise HTTPException(503, "GitHub ingestion is disabled until RELION_GITHUB_INGESTION_KEY is configured.")
    if not supplied_key or not hmac.compare_digest(supplied_key, expected_key):
        raise HTTPException(401, "Invalid GitHub ingestion key.")


class ActionsArtifactRequest(BaseModel):
    repository: str = Field(min_length=3, max_length=200)
    run_id: int = Field(gt=0)
    artifact_name: str | None = None
    project: str | None = None
    framework: str | None = None


class RepositoryReportRequest(BaseModel):
    repository: str = Field(min_length=3, max_length=200)
    commit_sha: str = Field(min_length=40, max_length=40)
    path: str = Field(min_length=1, max_length=500)
    project: str | None = None
    framework: str | None = None


@router.post("/actions/ingest")
def ingest_github_actions_artifact(
    request: ActionsArtifactRequest,
    db: Session = Depends(get_db),
    ingestion_key: str | None = Header(default=None, alias="X-RELION-GITHUB-INGESTION-KEY"),
) -> dict:
    _authorize_github_ingestion(ingestion_key)
    return ingest_actions_artifact(
        db,
        repository=request.repository,
        run_id=request.run_id,
        artifact_name=request.artifact_name,
        project=request.project,
        framework=request.framework,
    )


@router.post("/repository/ingest")
def ingest_github_repository_report(
    request: RepositoryReportRequest,
    db: Session = Depends(get_db),
    ingestion_key: str | None = Header(default=None, alias="X-RELION-GITHUB-INGESTION-KEY"),
) -> dict:
    _authorize_github_ingestion(ingestion_key)
    return ingest_repository_report(
        db,
        repository=request.repository,
        commit_sha=request.commit_sha,
        path=request.path,
        project=request.project,
        framework=request.framework,
    )
