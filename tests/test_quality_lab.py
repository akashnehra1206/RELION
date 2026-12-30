from datetime import datetime, timezone

from sqlalchemy import create_engine
from sqlalchemy.orm import Session

from relion_api.db.base import Base
from relion_api.db.models import Execution, Project
from relion_api.routes.executions import list_executions, quality_lab_overview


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
                   datetime(2026, 12, 29, tzinfo=timezone.utc), 5, 3, 1, 1)
        _execution(db, project, "playwright", "passed", "main",
                   datetime(2026, 12, 28, tzinfo=timezone.utc), 4, 4, 0, 0)
        _execution(db, other, "selenium", "passed", "develop",
                   datetime(2026, 12, 27, tzinfo=timezone.utc), 2, 2, 0, 0)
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
                   datetime(2026, 12, 29, tzinfo=timezone.utc), 5, 3, 1, 1)
        _execution(db, project, "playwright", "passed", "main",
                   datetime(2026, 12, 29, 10, tzinfo=timezone.utc), 4, 4, 0, 0)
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
                   datetime(2026, 12, 29, 23, 59, tzinfo=timezone.utc), 2, 1, 1, 0)
        _execution(db, project, "playwright", "passed", "main",
                   datetime(2026, 12, 30, 0, 1, tzinfo=timezone.utc), 2, 2, 0, 0)
        _execution(db, project, "playwright", "passed", "main",
                   datetime(2026, 12, 31, 0, 0, tzinfo=timezone.utc), 1, 1, 0, 0)
        db.commit()

        result = list_executions(
            project="web", framework="playwright", status="passed", branch="main",
            date_from=__import__("datetime").date(2026, 12, 29),
            date_to=__import__("datetime").date(2026, 12, 30),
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
