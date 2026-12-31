from datetime import UTC, date, datetime

from relion_api.db.base import Base
from relion_api.db.models import Execution, Project, TestResultRecord as DBTestResultRecord
from relion_api.routes.executions import (get_execution, list_executions, quality_lab_overview, quality_lab_failure_clusters, quality_lab_failure_trends)
from sqlalchemy import create_engine
from sqlalchemy.orm import Session


def _db():
    engine = create_engine("sqlite:///:memory:")
    Base.metadata.create_all(engine)
    return Session(engine)


def _execution(db, project, framework, status, branch, created_at, total, passed, failed, skipped):
    row = Execution(
        project_id=project.id,
        fingerprint=f"{project.slug}-{framework}-{branch}-{created_at.isoformat()}",
        external_execution_id=f"{project.slug}-{framework}-{branch}",
        framework=framework,
        status=status,
        total=total,
        passed=passed,
        failed=failed,
        skipped=skipped,
        unknown=0,
        generated_at=created_at,
        created_at=created_at,
        branch=branch,
    )
    db.add(row)
    return row


def test_quality_lab_filters_and_paginates_executions():
    with _db() as db:
        project = Project(slug="web", display_name="Web")
        other = Project(slug="api", display_name="API")
        db.add_all([project, other])
        db.flush()
        _execution(db, project, "playwright", "failed", "main",
                   datetime(2026, 12, 29, tzinfo=UTC), 5, 3, 1, 1)
        _execution(db, project, "playwright", "passed", "main",
                   datetime(2026, 12, 28, tzinfo=UTC), 4, 4, 0, 0)
        _execution(db, other, "selenium", "passed", "develop",
                   datetime(2026, 12, 27, tzinfo=UTC), 2, 2, 0, 0)
        db.commit()

        result = list_executions(
            project="web", framework="playwright", status=None, branch="main",
            date_from=None, date_to=None, limit=1, offset=1, db=db,
        )

        assert result["total"] == 2
        assert len(result["items"]) == 1
        assert result["items"][0]["status"] == "passed"
        assert result["items"][0]["project"] == "web"


def test_quality_lab_overview_calculates_totals_and_daily_trend():
    with _db() as db:
        project = Project(slug="web", display_name="Web")
        db.add(project)
        db.flush()
        _execution(db, project, "playwright", "failed", "main",
                   datetime(2026, 12, 29, tzinfo=UTC), 5, 3, 1, 1)
        _execution(db, project, "playwright", "passed", "main",
                   datetime(2026, 12, 29, 10, tzinfo=UTC), 4, 4, 0, 0)
        db.commit()

        result = quality_lab_overview(
            project="web", framework=None, status=None, branch=None,
            date_from=None, date_to=None, db=db,
        )

        assert result["summary"] == {
            "executions": 2, "tests": 9, "passed": 7, "failed": 1,
            "skipped": 1, "unknown": 0, "pass_rate": 87.5,
        }
        assert result["daily_trend"] == [{
            "date": "2026-12-29", "executions": 2, "passed": 7, "failed": 1, "skipped": 1,
        }]



def test_quality_lab_date_range_includes_both_calendar_days_and_status_filter():
    with _db() as db:
        project = Project(slug="web", display_name="Web")
        db.add(project)
        db.flush()
        _execution(db, project, "playwright", "failed", "main",
                   datetime(2026, 12, 29, 23, 59, tzinfo=UTC), 2, 1, 1, 0)
        _execution(db, project, "playwright", "passed", "main",
                   datetime(2026, 12, 30, 0, 1, tzinfo=UTC), 2, 2, 0, 0)
        _execution(db, project, "playwright", "passed", "main",
                   datetime(2026, 12, 31, 0, 0, tzinfo=UTC), 1, 1, 0, 0)
        db.commit()

        result = list_executions(
            project="web", framework="playwright", status="passed", branch="main",
            date_from=date(2026, 12, 29),
            date_to=date(2026, 12, 30),
            limit=10, offset=0, db=db,
        )

        assert result["total"] == 1
        assert result["items"][0]["created_at"].startswith("2026-12-30")


def test_quality_lab_empty_dataset_returns_no_pass_rate():
    with _db() as db:
        result = quality_lab_overview(
            project=None, framework=None, status=None, branch=None,
            date_from=None, date_to=None, db=db,
        )

        assert result["summary"] == {
            "executions": 0, "tests": 0, "passed": 0, "failed": 0,
            "skipped": 0, "unknown": 0, "pass_rate": None,
        }
        assert result["daily_trend"] == []

def test_get_execution_returns_test_failure_details_and_provenance():
    with _db() as db:
        project = Project(slug="web", display_name="Web")
        db.add(project)
        db.flush()
        execution = _execution(
            db, project, "selenium", "failed", "main",
            datetime(2026, 12, 30, tzinfo=UTC), 1, 0, 1, 0,
        )
        db.flush()
        db.add(
            DBTestResultRecord(
                execution_id=execution.id,
                name="validateEconomistJobsJourney",
                suite="economist.EconomistRegressionTest",
                status="failed",
                duration_ms=11618,
                error_message="Expected Logon but found Sign in or create an account",
                stack_trace="org.junit.ComparisonFailure: expected Logon",
            )
        )
        db.commit()

        result = get_execution(execution.id, db)

        assert result["id"] == execution.id
        assert result["project"] == "web"
        assert result["framework"] == "selenium"
        assert result["summary"]["failed"] == 1
        assert result["tests"] == [{
            "id": 1,
            "name": "validateEconomistJobsJourney",
            "suite": "economist.EconomistRegressionTest",
            "status": "failed",
            "duration_ms": 11618,
            "error_message": "Expected Logon but found Sign in or create an account",
            "stack_trace": "org.junit.ComparisonFailure: expected Logon",
        }]
        assert result["evidence"] == []
        assert result["observations"] == []




def test_failure_clusters_endpoint_groups_repeated_failures_across_frameworks():
    with _db() as db:
        project = Project(slug="web", display_name="Web")
        db.add(project)
        db.flush()
        first = _execution(db, project, "playwright", "failed", "main",
                           datetime(2026, 12, 29, tzinfo=UTC), 1, 0, 1, 0)
        second = _execution(db, project, "cypress", "failed", "main",
                            datetime(2026, 12, 30, tzinfo=UTC), 1, 0, 1, 0)
        db.flush()
        db.add_all([
            DBTestResultRecord(execution_id=first.id, name="checkout", status="failed",
                               error_message="HTTP 500 returned for request 123"),
            DBTestResultRecord(execution_id=second.id, name="checkout retry", status="failed",
                               error_message="HTTP 500 returned for request 456"),
        ])
        db.commit()
        result = quality_lab_failure_clusters(
            project="web", framework=None, branch="main", date_from=None,
            date_to=None, limit=50, db=db,
        )
        assert result["total_clusters"] == 1
        assert result["total_failures"] == 2
        assert result["items"][0]["affected_executions"] == 2
        assert set(result["items"][0]["frameworks"]) == {"playwright", "cypress"}


def test_quality_lab_failure_trends_endpoint_returns_daily_trends_and_flaky_candidates():
    with _db() as db:
        project = Project(slug="web", display_name="Web")
        db.add(project)
        db.flush()
        outcomes = ["passed", "failed", "passed", "failed", "passed"]
        for day, outcome in enumerate(outcomes, start=1):
            execution = _execution(
                db, project, "playwright", outcome, "main",
                datetime(2026, 12, day, tzinfo=UTC),
                1, 1 if outcome == "passed" else 0,
                1 if outcome == "failed" else 0, 0,
            )
            db.flush()
            db.add(
                DBTestResultRecord(
                    execution_id=execution.id,
                    name="checkout",
                    suite="orders",
                    status=outcome,
                )
            )
        db.commit()

        result = quality_lab_failure_trends(
            project="web", framework="playwright", branch="main",
            date_from=date(2026, 12, 1), date_to=date(2026, 12, 5),
            limit=10, db=db,
        )

        assert result["trend"]["overall"]["executions"] == 5
        assert result["trend"]["overall"]["pass_rate"] == 60.0
        assert result["flaky_candidates"]["count"] == 1
        candidate = result["flaky_candidates"]["items"][0]
        assert candidate["test_identity"] == "suite:orders::test:checkout"
        assert candidate["transitions"] == 4
        assert result["filters"]["project"] == "web"
