import hashlib
import os

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from relion_api.contracts.report import ReportEnvelope
from relion_api.db.models import Execution, IngestionObservation, Project, TestResultRecord


def report_fingerprint(report: ReportEnvelope, content_sha256: str) -> str:
    identity = "|".join([report.project, report.framework, report.execution_id, report.commit or "", content_sha256, str(report.metadata.get("data_class", "real")), str(report.metadata.get("environment", os.getenv("RELION_ENVIRONMENT", "development")))])
    return hashlib.sha256(identity.encode("utf-8")).hexdigest()

def persist_report(db: Session, report: ReportEnvelope, content: bytes) -> tuple[Execution, bool]:
    content_sha = hashlib.sha256(content).hexdigest()
    fingerprint = report_fingerprint(report, content_sha)
    existing = db.scalar(select(Execution).where(Execution.fingerprint == fingerprint))
    if existing is not None:
        _add_observation(db, existing.id, report, content_sha)
        db.commit()
        return existing, False

    project = db.scalar(select(Project).where(Project.slug == report.project))
    if project is None:
        project = Project(slug=report.project, display_name=report.project)
        db.add(project)
        db.flush()

    summary = report.summary
    metadata = dict(report.metadata)
    metadata.setdefault("data_class", "real")
    metadata.setdefault("environment", os.getenv("RELION_ENVIRONMENT", "development"))
    metadata.setdefault("data_origin", report.source_type.value)
    metadata.setdefault("source_type", report.source_type.value)
    status = "failed" if summary.failed else ("passed" if summary.total and summary.passed == summary.total else "unknown")
    execution = Execution(project_id=project.id, fingerprint=fingerprint, external_execution_id=report.execution_id,
        framework=report.framework, schema_version=report.schema_version, status=status,
        total=summary.total, passed=summary.passed, failed=summary.failed, skipped=summary.skipped,
        unknown=summary.unknown, started_at=report.started_at, generated_at=report.generated_at,
        duration_ms=report.duration_ms, branch=report.branch, commit_sha=report.commit,
        run_url=report.run_url, metadata_json=metadata)
    execution.tests = [TestResultRecord(name=t.name, suite=t.suite, status=t.status.value,
        duration_ms=t.duration_ms, error_message=t.error_message, stack_trace=t.stack_trace,
        external_test_id=t.external_test_id) for t in report.tests]
    db.add(execution)
    db.flush()
    _add_observation(db, execution.id, report, content_sha)
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        existing = db.scalar(select(Execution).where(Execution.fingerprint == fingerprint))
        if existing is None:
            raise
        _add_observation(db, existing.id, report, content_sha)
        db.commit()
        return existing, False
    db.refresh(execution)
    return execution, True

def _add_observation(db: Session, execution_id: int, report: ReportEnvelope, content_sha: str) -> None:
    source_ref = report.source_reference or report.run_url or report.commit
    exists = db.scalar(select(IngestionObservation.id).where(
        IngestionObservation.source_type == report.source_type.value,
        IngestionObservation.source_reference == source_ref,
        IngestionObservation.content_sha256 == content_sha))
    if exists is None:
        db.add(IngestionObservation(execution_id=execution_id, source_type=report.source_type.value,
            source_reference=source_ref, original_filename=report.original_filename, content_sha256=content_sha))
