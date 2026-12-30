from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload
from relion_api.db.session import get_db
from relion_api.db.models import Execution, Project

router = APIRouter(tags=["executions"])

@router.get("/executions")
def list_executions(project: str | None = None, limit: int = 50, db: Session = Depends(get_db)) -> dict:
    limit = max(1, min(limit, 200))
    query = select(Execution).options(selectinload(Execution.project)).order_by(Execution.created_at.desc()).limit(limit)
    if project:
        query = query.join(Project).where(Project.slug == project)
    rows = db.scalars(query).all()
    return {"items": [{"id": row.id, "project": row.project.slug, "framework": row.framework, "status": row.status, "total": row.total, "passed": row.passed, "failed": row.failed, "skipped": row.skipped, "started_at": row.started_at.isoformat() if row.started_at else None, "created_at": row.created_at.isoformat()} for row in rows]}

@router.get("/executions/{execution_id}")
def get_execution(execution_id: int, db: Session = Depends(get_db)) -> dict:
    row = db.scalar(select(Execution).options(selectinload(Execution.project), selectinload(Execution.tests), selectinload(Execution.observations)).where(Execution.id == execution_id))
    if row is None:
        raise HTTPException(404, "Execution not found")
    return {"id": row.id, "project": row.project.slug, "framework": row.framework, "status": row.status, "summary": {"total": row.total, "passed": row.passed, "failed": row.failed, "skipped": row.skipped}, "tests": [{"name": t.name, "suite": t.suite, "status": t.status, "duration_ms": t.duration_ms, "error_message": t.error_message, "stack_trace": t.stack_trace} for t in row.tests], "observations": [{"source_type": o.source_type, "source_reference": o.source_reference, "original_filename": o.original_filename, "content_sha256": o.content_sha256} for o in row.observations]}
