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
