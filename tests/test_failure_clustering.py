from datetime import UTC, datetime

from relion_api.db.models import Execution, Project, TestResultRecord
from relion_api.services.failure_clustering import cluster_failures, normalize_failure_signature


def test_normalized_signature_groups_volatile_numbers():
    assert normalize_failure_signature("HTTP 500 on request 123", None) == normalize_failure_signature(
        "HTTP 500 on request 456", None
    )


def test_cluster_groups_recurring_failures_across_executions():
    project = Project(slug="web", display_name="Web")
    first = Execution(id=1, project=project, framework="playwright",
                      created_at=datetime(2026, 12, 29, tzinfo=UTC))
    second = Execution(id=2, project=project, framework="cypress",
                       created_at=datetime(2026, 12, 30, tzinfo=UTC))
    first.tests = [TestResultRecord(name="checkout", status="failed",
                                    error_message="HTTP 500 returned for request 123")]
    second.tests = [TestResultRecord(name="checkout retry", status="failed",
                                     error_message="HTTP 500 returned for request 456")]
    result = cluster_failures([first, second])
    assert result["total_clusters"] == 1
    cluster = result["items"][0]
    assert cluster["category"] == "network_api"
    assert cluster["occurrences"] == 2
    assert cluster["affected_executions"] == 2
    assert cluster["frameworks"] == {"playwright": 1, "cypress": 1}


def test_cluster_ignores_non_failed_tests():
    project = Project(slug="web", display_name="Web")
    execution = Execution(id=1, project=project, framework="playwright",
                          created_at=datetime(2026, 12, 29, tzinfo=UTC))
    execution.tests = [TestResultRecord(name="healthy", status="passed")]
    result = cluster_failures([execution])
    assert result == {"total_clusters": 0, "total_failures": 0, "items": [], "limit": 50}
