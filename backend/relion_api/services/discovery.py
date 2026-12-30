"""Read-only GitHub discovery for registered repositories."""
from datetime import datetime, timezone
from fastapi import HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

from relion_api.db.models import RepositoryIntegration
from relion_api.services.github_ingestion import (
    API_ROOT, _request, _validate_repository,
    ingest_actions_artifact, ingest_repository_report,
)


def register_repository(db: Session, *, repository: str, project: str, framework: str,
                        source_type: str, branch: str = "main",
                        report_path: str | None = None,
                        artifact_name: str | None = None) -> RepositoryIntegration:
    _validate_repository(repository)
    if source_type not in {"actions", "repository"}:
        raise HTTPException(422, "source_type must be 'actions' or 'repository'.")
    if source_type == "repository" and not report_path:
        raise HTTPException(422, "report_path is required for repository discovery.")
    if source_type == "actions" and not artifact_name:
        raise HTTPException(422, "artifact_name is required for Actions discovery.")
    existing = db.scalar(select(RepositoryIntegration).where(
        RepositoryIntegration.repository == repository,
        RepositoryIntegration.source_type == source_type,
    ))
    if existing:
        raise HTTPException(409, "This repository and source type are already registered.")
    item = RepositoryIntegration(
        repository=repository, project_slug=project, framework=framework,
        source_type=source_type, branch=branch, report_path=report_path,
        artifact_name=artifact_name, enabled=True,
    )
    db.add(item)
    db.commit()
    db.refresh(item)
    return item


def scan_repositories(db: Session) -> dict:
    integrations = db.scalars(select(RepositoryIntegration).where(
        RepositoryIntegration.enabled.is_(True)
    ).order_by(RepositoryIntegration.id)).all()
    results = []
    for item in integrations:
        try:
            owner, name = _validate_repository(item.repository)
            if item.source_type == "actions":
                payload = _request(
                    f"{API_ROOT}/repos/{owner}/{name}/actions/runs?branch={item.branch}&per_page=20"
                )
                runs = sorted(payload.get("workflow_runs", []),
                              key=lambda run: run.get("id", 0))
                discovered = 0
                for run in runs:
                    run_id = int(run["id"])
                    if item.last_run_id is not None and run_id <= item.last_run_id:
                        continue
                    result = ingest_actions_artifact(
                        db, repository=item.repository, run_id=run_id,
                        artifact_name=item.artifact_name,
                        project=item.project_slug, framework=item.framework,
                    )
                    results.append({"integration_id": item.id, "run_id": run_id, **result})
                    item.last_run_id = max(item.last_run_id or 0, run_id)
                    discovered += 1
                item.last_checked_at = datetime.now(timezone.utc)
                db.commit()
                if not discovered:
                    results.append({"integration_id": item.id, "status": "no_new_runs"})
            else:
                commit = _request(f"{API_ROOT}/repos/{owner}/{name}/commits/{item.branch}")
                commit_sha = commit.get("sha")
                if commit_sha and commit_sha != item.last_commit_sha:
                    result = ingest_repository_report(
                        db, repository=item.repository, commit_sha=commit_sha,
                        path=item.report_path, project=item.project_slug,
                        framework=item.framework,
                    )
                    item.last_commit_sha = commit_sha
                    item.last_checked_at = datetime.now(timezone.utc)
                    db.commit()
                    results.append({"integration_id": item.id, "commit_sha": commit_sha, **result})
                else:
                    item.last_checked_at = datetime.now(timezone.utc)
                    db.commit()
                    results.append({"integration_id": item.id, "status": "no_report_change"})
        except Exception as exc:
            db.rollback()
            results.append({"integration_id": item.id, "status": "error",
                            "message": str(getattr(exc, "detail", exc))})
    return {"registered": len(integrations), "results": results}
