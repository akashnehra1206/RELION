import json
import os
from uuid import uuid4

import pytest
from sqlalchemy import select

from relion_api.db.models import Execution
from relion_api.db.session import SessionLocal
from relion_api.services.normalizer import normalize_json_report
from relion_api.services.persistence import persist_report


@pytest.mark.skipif(
    os.getenv("RELION_MYSQL_INTEGRATION") != "1",
    reason="MySQL integration test runs in the dedicated CI MySQL service.",
)
def test_mysql_persistence_and_deduplication():
    project = f"mysql-ci-{uuid4().hex[:12]}"
    payload = {
        "project": project,
        "framework": "playwright",
        "execution_id": "mysql-integration-run",
        "summary": {"total": 2, "passed": 1, "failed": 1},
        "tests": [
            {"name": "passes", "status": "passed"},
            {"name": "fails", "status": "failed", "error_message": "expected failure"},
        ],
    }
    raw = json.dumps(payload).encode()
    report = normalize_json_report(payload, "mysql-ci.json")

    with SessionLocal() as db:
        first, created = persist_report(db, report, raw)
        assert created is True
        assert first.total == 2
        assert first.passed == 1
        assert first.failed == 1

        second, duplicate_created = persist_report(db, report, raw)
        assert duplicate_created is False
        assert second.id == first.id

        stored = db.scalar(select(Execution).where(Execution.fingerprint == first.fingerprint))
        assert stored is not None
        assert stored.tests[1].error_message == "expected failure"
        assert len(stored.observations) == 1

@pytest.mark.skipif(
    os.getenv("RELION_MYSQL_INTEGRATION") != "1",
    reason="MySQL integration test runs in the dedicated CI MySQL service.",
)
def test_mysql_quality_lab_api_reads_persisted_execution():
    from datetime import UTC, datetime

    from fastapi import FastAPI
    from fastapi.testclient import TestClient

    from relion_api.contracts.report import SourceType
    from relion_api.db.session import get_db
    from relion_api.routes.executions import router as executions_router

    project = f"mysql-api-{uuid4().hex[:12]}"
    execution_id = f"mysql-api-run-{uuid4().hex}"
    payload = {
        "project": project,
        "framework": "selenium",
        "execution_id": execution_id,
        "source_type": SourceType.GITHUB_ACTIONS.value,
        "generated_at": datetime.now(UTC).isoformat(),
        "summary": {"total": 2, "passed": 1, "failed": 1, "skipped": 0},
        "tests": [
            {"name": "passes", "status": "passed"},
            {
                "name": "preserved selenium failure",
                "status": "failed",
                "error_message": "Expected heading did not match",
                "stack_trace": "AssertionError: heading mismatch",
            },
        ],
        "metadata": {
            "data_class": "real",
            "environment": "development",
            "data_origin": "github_actions",
        },
    }
    raw = json.dumps(payload).encode()
    report = normalize_json_report(payload, "mysql-api.json")

    with SessionLocal() as db:
        execution, created = persist_report(db, report, raw)
        assert created is True

        app = FastAPI()
        app.include_router(executions_router, prefix="/api/v1")

        def override_get_db():
            yield db

        app.dependency_overrides[get_db] = override_get_db

        with TestClient(app) as client:
            overview = client.get(
                "/api/v1/quality-lab/overview",
                params={"project": project, "data_class": "real"},
            )
            assert overview.status_code == 200
            assert overview.json()["summary"] == {
                "executions": 1,
                "tests": 2,
                "passed": 1,
                "failed": 1,
                "skipped": 0,
                "unknown": 0,
                "pass_rate": 50.0,
            }

            clusters = client.get(
                "/api/v1/quality-lab/failure-clusters",
                params={"project": project, "framework": "selenium"},
            )
            assert clusters.status_code == 200
            assert clusters.json()["total_failures"] == 1
            assert clusters.json()["items"][0]["sample_test"] == "preserved selenium failure"

            detail = client.get(f"/api/v1/executions/{execution.id}")
            assert detail.status_code == 200
            result = detail.json()
            assert result["data_class"] == "real"
            assert result["data_origin"] == "github_actions"
            failed_test = next(test for test in result["tests"] if test["status"] == "failed")
            assert failed_test["error_message"] == "Expected heading did not match"
            assert failed_test["stack_trace"] == "AssertionError: heading mismatch"

            inventory = client.get("/api/v1/quality-lab/data-inventory")
            assert inventory.status_code == 200
            inventory_result = inventory.json()
            assert inventory_result["total_executions"] >= 1
            assert inventory_result["data_classes"]["real"] >= 1
            assert inventory_result["origins"]["github_actions"] >= 1
            assert any(item["project"] == project for item in inventory_result["projects"])

