from datetime import UTC, datetime

from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import StaticPool

from relion_api.db.base import Base
from relion_api.db.models import EvidenceArtifact, Execution, Project, TestResultRecord
from relion_api.db.session import get_db
from relion_api.routes.executions import router as executions_router


def _client_with_persisted_executions() -> tuple[TestClient, Session]:
    engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.create_all(engine)
    session_factory = sessionmaker(bind=engine, expire_on_commit=False)
    db = session_factory()

    project = Project(slug="economist", display_name="Economist")
    db.add(project)
    db.flush()

    real_failure = Execution(
        project_id=project.id,
        fingerprint="economist-selenium-real-2026-12-30",
        external_execution_id="selenium-run-52708888848",
        framework="selenium",
        status="failed",
        total=1,
        passed=0,
        failed=1,
        skipped=0,
        unknown=0,
        generated_at=datetime(2026, 12, 30, 10, tzinfo=UTC),
        created_at=datetime(2026, 12, 30, 10, tzinfo=UTC),
        branch="main",
        metadata_json={
            "data_class": "real",
            "environment": "development",
            "data_origin": "github_actions",
        },
    )
    synthetic_pass = Execution(
        project_id=project.id,
        fingerprint="economist-playwright-synthetic-2026-12-31",
        external_execution_id="playwright-synthetic-1",
        framework="playwright",
        status="passed",
        total=2,
        passed=2,
        failed=0,
        skipped=0,
        unknown=0,
        generated_at=datetime(2026, 12, 31, 10, tzinfo=UTC),
        created_at=datetime(2026, 12, 31, 10, tzinfo=UTC),
        branch="main",
        metadata_json={
            "data_class": "synthetic",
            "environment": "development",
            "data_origin": "manual_upload",
        },
    )
    db.add_all([real_failure, synthetic_pass])
    db.flush()
    db.add(
        TestResultRecord(
            execution_id=real_failure.id,
            name="validateEconomistJobsJourney",
            suite="economist.EconomistRegressionTest",
            status="failed",
            duration_ms=11618,
            error_message="Expected Logon but found Sign in or create an account",
            stack_trace="org.junit.ComparisonFailure: expected Logon",
        )
    )
    db.add(
        TestResultRecord(
            execution_id=synthetic_pass.id,
            name="homepage loads",
            suite="smoke",
            status="passed",
        )
    )
    db.flush()
    selenium_test = db.query(TestResultRecord).filter_by(
        execution_id=real_failure.id
    ).one()
    db.add(
        EvidenceArtifact(
            execution_id=real_failure.id,
            test_result_id=selenium_test.id,
            original_filename="failure-screenshot.png",
            media_type="image/png",
            storage_key=f"{real_failure.id}/failure-screenshot.png",
            size_bytes=2048,
            content_sha256="d" * 64,
        )
    )
    db.commit()

    app = FastAPI()
    app.include_router(executions_router, prefix="/api/v1")

    def override_get_db():
        yield db

    app.dependency_overrides[get_db] = override_get_db
    return TestClient(app), db, selenium_test.id


def test_quality_lab_and_failure_intelligence_read_persisted_data_through_api():
    client, db, selenium_test_id = _client_with_persisted_executions()
    try:
        overview = client.get(
            "/api/v1/quality-lab/overview",
            params={
                "project": "economist",
                "data_class": "real",
                "environment": "development",
                "date_from": "2026-12-30",
                "date_to": "2026-12-31",
            },
        )
        assert overview.status_code == 200
        assert overview.json()["summary"] == {
            "executions": 1,
            "tests": 1,
            "passed": 0,
            "failed": 1,
            "skipped": 0,
            "unknown": 0,
            "pass_rate": 0.0,
        }
        assert overview.json()["daily_trend"] == [
            {
                "date": "2026-12-30",
                "executions": 1,
                "passed": 0,
                "failed": 1,
                "skipped": 0,
            }
        ]

        clusters = client.get(
            "/api/v1/quality-lab/failure-clusters",
            params={
                "project": "economist",
                "framework": "selenium",
                "data_class": "real",
                "environment": "development",
            },
        )
        assert clusters.status_code == 200
        cluster_result = clusters.json()
        assert cluster_result["total_clusters"] == 1
        assert cluster_result["total_failures"] == 1
        cluster = cluster_result["items"][0]
        assert cluster["category"] == "assertion"
        assert cluster["sample_test"] == "validateEconomistJobsJourney"
        assert cluster["frameworks"] == {"selenium": 1}

        execution_id = db.query(Execution).filter_by(framework="selenium").one().id
        detail = client.get(f"/api/v1/executions/{execution_id}")
        assert detail.status_code == 200
        detail_result = detail.json()
        assert detail_result["data_class"] == "real"
        assert detail_result["data_origin"] == "github_actions"
        assert detail_result["summary"]["failed"] == 1
        assert detail_result["tests"][0]["status"] == "failed"
        assert detail_result["tests"][0]["error_message"] == (
            "Expected Logon but found Sign in or create an account"
        )
        assert detail_result["tests"][0]["stack_trace"] == (
            "org.junit.ComparisonFailure: expected Logon"
        )
        assert detail_result["tests"][0]["id"] == selenium_test_id
        assert detail_result["evidence"] == [
            {
                "id": detail_result["evidence"][0]["id"],
                "test_result_id": selenium_test_id,
                "filename": "failure-screenshot.png",
                "source_path": None,
                "media_type": "image/png",
                "size_bytes": 2048,
                "download_url": (
                    f"/api/v1/evidence/{detail_result['evidence'][0]['id']}/content"
                ),
            }
        ]

        inventory = client.get("/api/v1/quality-lab/data-inventory")
        assert inventory.status_code == 200
        assert inventory.json()["total_executions"] == 2
        assert inventory.json()["data_classes"] == {
            "benchmark": 0,
            "synthetic": 1,
            "real": 1,
            "legacy_unclassified": 0,
        }
        assert inventory.json()["origins"] == {
            "github_actions": 1,
            "manual_upload": 1,
        }
    finally:
        client.close()
        db.close()


def test_failure_context_classifies_failures_and_keeps_ambiguous_evidence_unmatched():
    client, db, test_id = _client_with_persisted_executions()
    try:
        test = db.get(TestResultRecord, test_id)
        execution_id = test.execution_id
        db.add_all([
            EvidenceArtifact(
                execution_id=execution_id,
                test_result_id=None,
                original_filename="trace.zip",
                source_path="playwright/test-results/validateEconomistJobsJourney/trace.zip",
                media_type="application/zip",
                storage_key=f"{execution_id}/inferred-trace.zip",
                size_bytes=512,
                content_sha256="e" * 64,
            ),
            EvidenceArtifact(
                execution_id=execution_id,
                test_result_id=None,
                original_filename="run.log",
                source_path="artifacts/general/run.log",
                media_type="text/plain",
                storage_key=f"{execution_id}/unmatched-run.log",
                size_bytes=128,
                content_sha256="f" * 64,
            ),
        ])
        db.commit()

        response = client.get(f"/api/v1/executions/{execution_id}/failure-context")
        assert response.status_code == 200
        result = response.json()
        assert result["summary"] == {
            "failed_tests": 1,
            "matched_evidence": 2,
            "unmatched_evidence": 1,
        }
        failure = result["failed_tests"][0]
        assert failure["test_result_id"] == test_id
        assert failure["classification"]["primary_category"] == "assertion"
        assert failure["classification"]["rule_id"] == "ASSERT"
        assert {item["association"] for item in failure["evidence"]} == {
            "explicit", "inferred"
        }
        assert result["unmatched_evidence"][0]["filename"] == "run.log"
        assert db.get(TestResultRecord, test_id).status == "failed"
    finally:
        client.close()
        db.close()
