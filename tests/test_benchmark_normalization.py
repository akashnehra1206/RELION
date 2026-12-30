from pathlib import Path

from relion_api.contracts.report import TestStatus
from relion_api.services.normalizer import normalize_junit_xml


def test_forge_benchmark_junit_sample_normalizes_with_failure_evidence():
    fixture = (
        Path(__file__).parent
        / "fixtures"
        / "failure_intelligence"
        / "benchmark"
        / "samples"
        / "forge"
        / "cypress-junit.xml"
    )
    report = normalize_junit_xml(fixture.read_bytes(), fixture.name)

    assert report.framework == "junit"
    assert report.summary.total == 12
    assert report.summary.failed == 2
    assert report.summary.skipped == 1
    failed = [item for item in report.tests if item.status == TestStatus.FAILED]
    assert len(failed) == 2
    assert "expected 200 to equal 401" in (failed[0].error_message or "")
    assert "Expected discount to be 10%" in (failed[1].error_message or "")
