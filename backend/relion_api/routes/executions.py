from datetime import UTC, date, datetime, time, timedelta
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import func, select
from sqlalchemy.orm import Session, selectinload

from relion_api.contracts.report import TestResult, TestStatus
from relion_api.db.models import EvidenceArtifact, Execution, Project
from relion_api.db.session import get_db
from relion_api.services.evidence_matching import match_evidence_to_test
from relion_api.services.failure_classifier import classify_failure
from relion_api.services.failure_clustering import cluster_failures
from relion_api.services.failure_trends import build_failure_trends

router = APIRouter(tags=["executions"])


def _filtered_query(
    project: str | None,
    framework: str | None,
    status: str | None,
    branch: str | None,
    date_from: date | None,
    date_to: date | None,
    data_class: str | None = None,
    environment: str | None = None,
):
    query = select(Execution).join(Project).options(selectinload(Execution.project))
    if project:
        query = query.where(Project.slug == project)
    if framework:
        query = query.where(Execution.framework == framework)
    if status:
        query = query.where(Execution.status == status)
    if branch:
        query = query.where(Execution.branch == branch)
    if date_from:
        query = query.where(Execution.created_at >= datetime.combine(date_from, time.min, UTC))
    if date_to:
        query = query.where(Execution.created_at < datetime.combine(date_to + timedelta(days=1), time.min, UTC))
    if data_class:
        query = query.where(func.coalesce(Execution.metadata_json["data_class"].as_string(), "legacy_unclassified") == data_class)
    if environment:
        query = query.where(func.coalesce(Execution.metadata_json["environment"].as_string(), "unknown") == environment)
    return query


def _execution_item(row: Execution) -> dict:
    return {
        "id": row.id,
        "project": row.project.slug,
        "framework": row.framework,
        "status": row.status,
        "total": row.total,
        "passed": row.passed,
        "failed": row.failed,
        "skipped": row.skipped,
        "unknown": row.unknown,
        "started_at": row.started_at.isoformat() if row.started_at else None,
        "created_at": row.created_at.isoformat(),
        "duration_ms": row.duration_ms,
        "branch": row.branch,
        "commit_sha": row.commit_sha,
        "run_url": row.run_url,
        "data_class": (row.metadata_json or {}).get("data_class", "legacy_unclassified"),
        "environment": (row.metadata_json or {}).get("environment", "unknown"),
        "data_origin": (row.metadata_json or {}).get("data_origin", "unknown"),
        "source_type": (row.metadata_json or {}).get("source_type", "unknown"),
    }


def _filters(
    project: str | None,
    framework: str | None,
    status: str | None,
    branch: str | None,
    date_from: date | None,
    date_to: date | None,
    data_class: str | None = None,
    environment: str | None = None,
):
    if date_from and date_to and date_from > date_to:
        raise HTTPException(422, "date_from must be on or before date_to")
    return _filtered_query(project, framework, status, branch, date_from, date_to, data_class, environment)


@router.get("/executions")
def list_executions(
    project: str | None = None,
    framework: str | None = None,
    status: str | None = None,
    branch: str | None = None,
    date_from: date | None = None,
    date_to: date | None = None,
    data_class: Annotated[str | None, Query(pattern="^(real|synthetic|benchmark|legacy_unclassified)$")] = None,
    environment: Annotated[str | None, Query(pattern="^(development|staging|production|unknown)$")] = None,
    limit: int = Query(default=50, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
    db: Session = Depends(get_db),
) -> dict:
    query = _filters(project, framework, status, branch, date_from, date_to, data_class, environment)
    rows = db.scalars(query.order_by(Execution.created_at.desc(), Execution.id.desc()).offset(offset).limit(limit)).all()
    total = db.scalar(select(func.count()).select_from(query.order_by(None).subquery())) or 0
    return {"items": [_execution_item(row) for row in rows], "total": total, "limit": limit, "offset": offset}


@router.get("/quality-lab/overview")
def quality_lab_overview(
    project: str | None = None,
    framework: str | None = None,
    status: str | None = None,
    branch: str | None = None,
    date_from: date | None = None,
    date_to: date | None = None,
    data_class: Annotated[str | None, Query(pattern="^(real|synthetic|benchmark|legacy_unclassified)$")] = None,
    environment: Annotated[str | None, Query(pattern="^(development|staging|production|unknown)$")] = None,
    db: Session = Depends(get_db),
) -> dict:
    query = _filters(project, framework, status, branch, date_from, date_to, data_class, environment)
    rows = db.scalars(query.order_by(Execution.created_at.asc(), Execution.id.asc())).all()
    totals = {
        "executions": len(rows),
        "tests": sum(row.total for row in rows),
        "passed": sum(row.passed for row in rows),
        "failed": sum(row.failed for row in rows),
        "skipped": sum(row.skipped for row in rows),
        "unknown": sum(row.unknown for row in rows),
    }
    eligible = totals["passed"] + totals["failed"]
    totals["pass_rate"] = round(totals["passed"] / eligible * 100, 2) if eligible else None

    by_day: dict[str, dict] = {}
    for row in rows:
        day = row.created_at.date().isoformat()
        bucket = by_day.setdefault(day, {"date": day, "executions": 0, "passed": 0, "failed": 0, "skipped": 0})
        bucket["executions"] += 1
        bucket["passed"] += row.passed
        bucket["failed"] += row.failed
        bucket["skipped"] += row.skipped

    return {"summary": totals, "daily_trend": list(by_day.values())}


@router.get("/quality-lab/failure-clusters")
def quality_lab_failure_clusters(
    project: str | None = None,
    framework: str | None = None,
    branch: str | None = None,
    date_from: date | None = None,
    date_to: date | None = None,
    data_class: Annotated[str | None, Query(pattern="^(real|synthetic|benchmark|legacy_unclassified)$")] = None,
    environment: Annotated[str | None, Query(pattern="^(development|staging|production|unknown)$")] = None,
    limit: int = Query(default=50, ge=1, le=200),
    db: Session = Depends(get_db),
) -> dict:
    """Return recurring failure groups within the selected execution window."""
    query = _filters(project, framework, None, branch, date_from, date_to, data_class, environment)
    rows = db.scalars(
        query.options(selectinload(Execution.tests))
        .order_by(Execution.created_at.desc(), Execution.id.desc())
    ).all()
    result = cluster_failures(rows, limit=limit)
    result["filters"] = {
        "project": project, "framework": framework, "branch": branch,
        "date_from": date_from.isoformat() if date_from else None,
        "date_to": date_to.isoformat() if date_to else None,
        "data_class": data_class, "environment": environment,
    }
    return result


@router.get("/quality-lab/failure-trends")
def quality_lab_failure_trends(
    project: str | None = None,
    framework: str | None = None,
    branch: str | None = None,
    date_from: date | None = None,
    date_to: date | None = None,
    data_class: Annotated[str | None, Query(pattern="^(real|synthetic|benchmark|legacy_unclassified)$")] = None,
    environment: Annotated[str | None, Query(pattern="^(development|staging|production|unknown)$")] = None,
    limit: int = Query(default=50, ge=1, le=200),
    db: Session = Depends(get_db),
) -> dict:
    """Return daily execution trends and evidence-backed flaky-test candidates."""
    query = _filters(project, framework, None, branch, date_from, date_to, data_class, environment)
    rows = db.scalars(
        query.options(selectinload(Execution.tests))
        .order_by(Execution.created_at.asc(), Execution.id.asc())
    ).all()
    result = build_failure_trends(rows, limit=limit)
    result["filters"] = {
        "project": project,
        "framework": framework,
        "branch": branch,
        "date_from": date_from.isoformat() if date_from else None,
        "date_to": date_to.isoformat() if date_to else None,
        "data_class": data_class, "environment": environment,
    }
    return result


@router.get("/quality-lab/data-inventory")
def quality_lab_data_inventory(db: Session = Depends(get_db)) -> dict:
    """Summarise execution data classes and lineage with database-side aggregation."""
    data_class_expr = func.coalesce(Execution.metadata_json["data_class"].as_string(), "legacy_unclassified")
    environment_expr = func.coalesce(Execution.metadata_json["environment"].as_string(), "unknown")
    origin_expr = func.coalesce(
        Execution.metadata_json["data_origin"].as_string(),
        Execution.metadata_json["source_type"].as_string(),
        "unknown",
    )
    classes = {"benchmark": 0, "synthetic": 0, "real": 0, "legacy_unclassified": 0}
    for data_class, count in db.execute(
        select(data_class_expr, func.count(Execution.id)).group_by(data_class_expr)
    ):
        classes[data_class if data_class in classes else "legacy_unclassified"] += count
    environments = dict(db.execute(
        select(environment_expr, func.count(Execution.id)).group_by(environment_expr)
    ).all())
    origins = dict(db.execute(
        select(origin_expr, func.count(Execution.id)).group_by(origin_expr)
    ).all())
    project_rows = db.execute(
        select(Project.slug, func.count(Execution.id), func.coalesce(func.sum(Execution.total), 0))
        .join(Execution, Execution.project_id == Project.id)
        .group_by(Project.slug)
        .order_by(Project.slug)
    ).all()
    return {
        "total_executions": sum(classes.values()),
        "total_tests": db.scalar(select(func.coalesce(func.sum(Execution.total), 0))) or 0,
        "data_classes": classes,
        "environments": environments,
        "origins": origins,
        "projects": [
            {"project": slug, "executions": executions, "tests": tests}
            for slug, executions, tests in project_rows
        ],
        "cleanup_safe": True,
        "cleanup_note": "Data class and provenance are tracked. No bulk deletion is performed by this endpoint.",
    }


@router.get("/executions/{execution_id}/failure-context")
def execution_failure_context(execution_id: int, db: Session = Depends(get_db)) -> dict:
    """Return explainable failure classifications and conservatively matched evidence."""
    execution = db.scalar(
        select(Execution)
        .options(selectinload(Execution.tests), selectinload(Execution.project))
        .where(Execution.id == execution_id)
    )
    if execution is None:
        raise HTTPException(404, "Execution not found")
    evidence = db.scalars(
        select(EvidenceArtifact)
        .where(EvidenceArtifact.execution_id == execution_id)
        .order_by(EvidenceArtifact.created_at, EvidenceArtifact.id)
    ).all()

    evidence_by_test: dict[int, list[EvidenceArtifact]] = {}
    unmatched = []
    for item in evidence:
        test_id = item.test_result_id
        if test_id is None:
            test_id = match_evidence_to_test(item.source_path, execution.tests)
        if test_id is None:
            unmatched.append(item)
        else:
            evidence_by_test.setdefault(test_id, []).append(item)

    failures = []
    for test in execution.tests:
        if test.status != TestStatus.FAILED.value:
            continue
        classification = classify_failure(
            TestResult(
                name=test.name,
                suite=test.suite,
                status=TestStatus.FAILED,
                error_message=test.error_message,
                stack_trace=test.stack_trace,
            )
        )
        failures.append({
            "test_result_id": test.id,
            "name": test.name,
            "suite": test.suite,
            "status": test.status,
            "duration_ms": test.duration_ms,
            "error_message": test.error_message,
            "stack_trace": test.stack_trace,
            "classification": classification.to_dict() if classification else None,
            "evidence": [
                {
                    "id": item.id,
                    "filename": item.original_filename,
                    "source_path": item.source_path,
                    "media_type": item.media_type,
                    "size_bytes": item.size_bytes,
                    "download_url": f"/api/v1/evidence/{item.id}/content",
                    "association": "explicit" if item.test_result_id == test.id else "inferred",
                }
                for item in evidence_by_test.get(test.id, [])
            ],
        })
    return {
        "execution_id": execution.id,
        "project": execution.project.slug,
        "framework": execution.framework,
        "branch": execution.branch,
        "commit_sha": execution.commit_sha,
        "run_url": execution.run_url,
        "failed_tests": failures,
        "unmatched_evidence": [
            {
                "id": item.id,
                "filename": item.original_filename,
                "source_path": item.source_path,
                "media_type": item.media_type,
                "size_bytes": item.size_bytes,
                "download_url": f"/api/v1/evidence/{item.id}/content",
                "association": "unmatched",
            }
            for item in unmatched
        ],
        "summary": {
            "failed_tests": len(failures),
            "matched_evidence": sum(len(items) for items in evidence_by_test.values()),
            "unmatched_evidence": len(unmatched),
        },
    }


@router.get("/executions/{execution_id}")
def get_execution(execution_id: int, db: Session = Depends(get_db)) -> dict:
    row = db.scalar(select(Execution).options(selectinload(Execution.project), selectinload(Execution.tests), selectinload(Execution.observations)).where(Execution.id == execution_id))
    if row is None:
        raise HTTPException(404, "Execution not found")
    evidence = db.scalars(
        select(EvidenceArtifact)
        .where(EvidenceArtifact.execution_id == row.id)
        .order_by(EvidenceArtifact.created_at, EvidenceArtifact.id)
    ).all()
    return {
        "id": row.id,
        "project": row.project.slug,
        "framework": row.framework,
        "status": row.status,
        "data_class": (row.metadata_json or {}).get("data_class", "legacy_unclassified"),
        "environment": (row.metadata_json or {}).get("environment", "unknown"),
        "data_origin": (row.metadata_json or {}).get("data_origin", "unknown"),
        "summary": {
            "total": row.total, "passed": row.passed, "failed": row.failed,
            "skipped": row.skipped, "unknown": row.unknown,
        },
        "tests": [
            {
                "id": t.id, "name": t.name, "suite": t.suite, "status": t.status,
                "duration_ms": t.duration_ms, "error_message": t.error_message,
                "stack_trace": t.stack_trace,
            }
            for t in row.tests
        ],
        "evidence": [
            {
                "id": item.id, "test_result_id": item.test_result_id,
                "filename": item.original_filename, "source_path": item.source_path, "media_type": item.media_type,
                "size_bytes": item.size_bytes,
                "download_url": f"/api/v1/evidence/{item.id}/content",
            }
            for item in evidence
        ],
        "observations": [
            {
                "source_type": o.source_type, "source_reference": o.source_reference,
                "original_filename": o.original_filename, "content_sha256": o.content_sha256,
            }
            for o in row.observations
        ],
    }
