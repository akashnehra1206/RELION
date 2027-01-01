"""Read-only GitHub discovery for registered repositories."""
from datetime import UTC, datetime
from fnmatch import fnmatchcase

from fastapi import HTTPException
from sqlalchemy import select
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from relion_api.db.models import RepositoryIntegration
from relion_api.services.github_ingestion import (
    API_ROOT,
    _request,
    _validate_repository,
    ingest_actions_artifact,
    ingest_repository_report,
)
from relion_api.services.evidence_archive import EVIDENCE_MEDIA_TYPES



def register_repository(
    db: Session,
    *,
    repository: str,
    project: str,
    framework: str,
    source_type: str,
    branch: str = "main",
    report_path: str | None = None,
    artifact_name: str | None = None,
    evidence_patterns: list[str] | None = None,
) -> RepositoryIntegration:
    _validate_repository(repository)
    if source_type not in {"actions", "repository"}:
        raise HTTPException(422, "source_type must be 'actions' or 'repository'.")
    if source_type == "repository" and not report_path:
        raise HTTPException(422, "report_path is required for repository discovery.")
    if source_type == "actions" and not artifact_name:
        raise HTTPException(422, "artifact_name is required for Actions discovery.")
    patterns = evidence_patterns or []
    if len(patterns) > 50:
        raise HTTPException(422, "At most 50 evidence patterns may be configured.")
    for pattern in patterns:
        candidate = pattern.strip()
        if (
            not candidate
            or candidate.startswith("/")
            or "\\" in candidate
            or ".." in candidate.split("/")
            or ":" in candidate.split("/")[0]
            or not any(candidate.lower().endswith(suffix) for suffix in EVIDENCE_MEDIA_TYPES)
        ):
            raise HTTPException(
                422,
                "Evidence patterns must be safe repository-relative globs with supported evidence extensions.",
            )
    existing = db.scalar(
        select(RepositoryIntegration).where(
            RepositoryIntegration.repository == repository,
            RepositoryIntegration.source_type == source_type,
        )
    )
    if existing:
        raise HTTPException(409, "This repository and source type are already registered.")
    item = RepositoryIntegration(
        repository=repository,
        project_slug=project,
        framework=framework,
        source_type=source_type,
        branch=branch,
        report_path=report_path,
        artifact_name=artifact_name,
        evidence_patterns=patterns,
        enabled=True,
    )
    db.add(item)
    db.commit()
    db.refresh(item)
    return item


def _actions_runs(owner: str, name: str, branch: str, last_run_id: int | None) -> list[dict]:
    """Fetch runs newer than the cursor without relying on a fixed 20-run window.

    On first registration, intentionally establish a baseline from the latest 20
    runs. On subsequent scans, page backwards until the saved run cursor is found.
    """
    runs: list[dict] = []
    page = 1
    page_size = 20 if last_run_id is None else 100
    while True:
        payload = _request(
            f"{API_ROOT}/repos/{owner}/{name}/actions/runs"
            f"?branch={branch}&per_page={page_size}&page={page}"
        )
        page_runs = payload.get("workflow_runs", [])
        if not page_runs:
            break
        runs.extend(page_runs)
        if last_run_id is None or any(
            int(run.get("id", 0)) <= last_run_id for run in page_runs
        ):
            break
        if len(page_runs) < page_size:
            break
        page += 1
    return sorted(runs, key=lambda run: int(run.get("id", 0)))



def _repository_evidence_paths(
    owner: str, name: str, commit_sha: str, patterns: list[str]
) -> list[str]:
    """Resolve configured evidence globs against one immutable Git commit."""
    if not patterns:
        return []
    tree = _request(
        f"{API_ROOT}/repos/{owner}/{name}/git/trees/{commit_sha}?recursive=1"
    )
    if tree.get("truncated"):
        raise HTTPException(
            413, "GitHub repository tree is too large for complete evidence discovery."
        )
    paths = sorted(
        entry["path"]
        for entry in tree.get("tree", [])
        if entry.get("type") == "blob"
        and any(
            fnmatchcase(entry.get("path", ""), pattern)
            # A **/ segment also matches zero directory levels, as users
            # expect from recursive evidence globs.
            or fnmatchcase(entry.get("path", ""), pattern.replace("/**/", "/"))
            for pattern in patterns
        )
    )
    if len(paths) > 200:
        raise HTTPException(
            413, "Configured evidence patterns matched more than 200 files."
        )
    return paths


def scan_repositories(db: Session) -> dict:
    integrations = db.scalars(
        select(RepositoryIntegration)
        .where(RepositoryIntegration.enabled.is_(True))
        .order_by(RepositoryIntegration.id)
    ).all()
    results = []
    for item in integrations:
        try:
            owner, name = _validate_repository(item.repository)
            if item.source_type == "actions":
                runs = _actions_runs(owner, name, item.branch, item.last_run_id)
                discovered = 0
                for run in runs:
                    run_id = int(run["id"])
                    if item.last_run_id is not None and run_id <= item.last_run_id:
                        continue
                    try:
                        result = ingest_actions_artifact(
                            db,
                            repository=item.repository,
                            run_id=run_id,
                            artifact_name=item.artifact_name,
                            project=item.project_slug,
                            framework=item.framework,
                        )
                    except (HTTPException, SQLAlchemyError, ValueError, TypeError, KeyError) as exc:
                        db.rollback()
                        results.append(
                            {
                                "integration_id": item.id,
                                "run_id": run_id,
                                "status": "error",
                                "message": str(getattr(exc, "detail", exc)),
                            }
                        )
                        # Do not advance past a failed run. The next scan retries it.
                        break
                    results.append(
                        {"integration_id": item.id, "run_id": run_id, **result}
                    )
                    item.last_run_id = run_id
                    db.commit()
                    discovered += 1
                item.last_checked_at = datetime.now(UTC)
                db.commit()
                if not discovered and not any(
                    row.get("integration_id") == item.id
                    and row.get("status") == "error"
                    for row in results
                ):
                    results.append(
                        {"integration_id": item.id, "status": "no_new_runs"}
                    )
            else:
                commit = _request(
                    f"{API_ROOT}/repos/{owner}/{name}/commits/{item.branch}"
                )
                commit_sha = commit.get("sha")
                if commit_sha and commit_sha != item.last_commit_sha:
                    evidence_paths = _repository_evidence_paths(
                        owner, name, commit_sha, item.evidence_patterns or []
                    )
                    result = ingest_repository_report(
                        db,
                        repository=item.repository,
                        commit_sha=commit_sha,
                        path=item.report_path,
                        project=item.project_slug,
                        framework=item.framework,
                        evidence_paths=evidence_paths,
                    )
                    item.last_commit_sha = commit_sha
                    item.last_checked_at = datetime.now(UTC)
                    db.commit()
                    results.append(
                        {"integration_id": item.id, "commit_sha": commit_sha, **result}
                    )
                else:
                    item.last_checked_at = datetime.now(UTC)
                    db.commit()
                    results.append(
                        {"integration_id": item.id, "status": "no_report_change"}
                    )
        except (HTTPException, SQLAlchemyError, ValueError, TypeError, KeyError) as exc:
            db.rollback()
            results.append(
                {
                    "integration_id": item.id,
                    "status": "error",
                    "message": str(getattr(exc, "detail", exc)),
                }
            )
    return {"registered": len(integrations), "results": results}
